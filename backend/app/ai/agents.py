"""AI-C: procurement agents (optional bonus). Small and strictly limited (docs/DESIGN.md section 10, PS guardrails G1-G8).

 * Plain Python, no agent framework. An "agent" here is a function that reads real data through existing services,
   decides what to propose using CODE rules, and records every step. Language models are not needed for the decisions.
 * G1 least privilege : each agent has an ALLOW-LIST of tools; everything else is BLOCKED.
 * G2 human approval : tools in NEEDS_HUMAN only create a PROPOSED action. A manager approves or rejects it.
 * G3 hard limits    : draft requisition <= INR 1,00,000, at most 6 tool calls per run, 15 second timeout.
 * G4 authority      : there is NO tool for approve / reject / release / pay / change the matrix.
 * G5 explained      : every action stores reason, inputs, sources (documents) and confidence.
 * G6 audit trail    : every call is one row in agent_action; rows are only ever updated by a human decision.
 * G7 injection      : agents build messages from structured fields only; free text is never read as instructions.
 * G8 kill switch    : staff can pause all agents or a single agent (agent_setting table).
"""
import math
import re
import time
from datetime import datetime, time as dtime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import config
from app.ai import ai_b
from app.errors import BusinessRuleError, Conflict, NotFound
from app.models import (AgentAction, AgentSetting, AppUser, CostCenter, Invoice, OfficeStock, PurchaseOrder,
                        Requisition)
from app.money import money_str
from app.services import invoice_service, po_service, pricing_service, requisition_service
from app.services.repo import audit

ALLOWED_TOOLS = {                                         # G1
    "reorder_agent": {"read_stock_levels", "lookup_reorder_rule", "draft_requisition"},
    "invoice_agent": {"read_invoice_hold", "draft_supplier_query"},
    "approval_agent": {"list_overdue_approvals", "send_reminder", "propose_escalation"},
    "delivery_agent": {"list_late_deliveries", "notify_requester", "propose_expedite"},
}
NEEDS_HUMAN = {"draft_requisition", "draft_supplier_query", "propose_escalation", "propose_expedite"}   # G2
RUN_TIMEOUT_SECONDS = 15
COVER_TARGET_DAYS = 20          # a reorder draft buys 20 days of usage (4.5 boxes/day -> 90 boxes)
DEFAULT_REORDER_DAYS = 10       # used only if the policy cannot be found by AI-B


class Run:
    """One agent run: counts the steps (G3) and remembers who started it."""

    def __init__(self, db: Session, user: AppUser, agent: str):
        self.db, self.user, self.agent = db, user, agent
        self.steps, self.started, self.made = 0, time.time(), []

    def call(self, tool: str, inp: dict, out: dict, reason: str, confidence: float | None = None,
             sources: list | None = None) -> AgentAction:
        """The ONLY door an agent uses to act. Every guardrail check happens here."""
        if tool not in ALLOWED_TOOLS.get(self.agent, set()):                                  # G1 + G4
            return self._log(tool, inp, {"error": "tool not allowed"},
                             "Blocked: agents may never approve, reject, release or pay.", "BLOCKED", "G4")
        if self.steps >= config.AGENT_MAX_STEPS or time.time() - self.started > RUN_TIMEOUT_SECONDS:   # G3
            return self._log(tool, inp, {"error": "limit reached"},
                             f"Blocked: a run may use at most {config.AGENT_MAX_STEPS} steps / {RUN_TIMEOUT_SECONDS} seconds.",
                             "BLOCKED", "G3")
        self.steps += 1
        status = "PROPOSED" if tool in NEEDS_HUMAN else "EXECUTED"                          # G2
        return self._log(tool, inp, out, reason, status, "", confidence, sources)

    def _log(self, tool, inp, out, reason, status, guardrail, confidence=None, sources=None) -> AgentAction:
        row = AgentAction(organization_id=self.user.organization_id, agent=self.agent, tool=tool, input=inp, output=out,
                          reason=reason[:500], status=status, guardrail_id=guardrail, sources=sources or [],
                          confidence=round(confidence, 2) if confidence is not None else None)
        self.db.add(row)
        self.db.flush()
        self.made.append(row)
        return row


# ---------------------------------------------------------------- kill switch (G8)
def set_paused(db: Session, user: AppUser, agent: str, paused: bool) -> None:
    if agent != "ALL" and agent not in ALLOWED_TOOLS:
        raise BusinessRuleError("Unknown agent.")
    row = db.scalars(select(AgentSetting).where(AgentSetting.organization_id == user.organization_id,
                                                AgentSetting.agent == agent)).first()
    if row is None:
        row = AgentSetting(organization_id=user.organization_id, agent=agent)
        db.add(row)
    row.paused = paused
    audit(db, user.organization_id, user.id, "AGENT_PAUSED" if paused else "AGENT_RESUMED", "agent", None, agent)


def paused_agents(db: Session, org_id: int) -> list[str]:
    return [s.agent for s in db.scalars(select(AgentSetting).where(AgentSetting.organization_id == org_id,
                                                                    AgentSetting.paused.is_(True)))]


# ---------------------------------------------------------------- the agents
def run_reorder_agent(run: Run) -> None:
    """Days of cover = on hand / daily usage. Below the policy limit -> propose a draft requisition (never submit)."""
    db, user = run.db, run.user
    rows = db.scalars(select(OfficeStock).where(OfficeStock.organization_id == user.organization_id)).all()
    covers = [{"sku": r.sku, "location": r.location, "on_hand": r.on_hand, "daily_usage": float(r.daily_usage),
               "cover_days": round(r.on_hand / float(r.daily_usage), 1)} for r in rows]
    run.call("read_stock_levels", {}, {"items": covers}, f"Read {len(covers)} stock lines")

    # the reorder limit is read from the approved Procurement Policy through AI-B (RAG), not hard-coded
    limit_days, sources = reorder_rule(db, user)
    run.call("lookup_reorder_rule", {"question": "when to reorder consumables"},
             {"reorder_below_days": limit_days}, f"Policy says reorder when cover is below {limit_days} days",
             sources=sources)

    for row, cover in zip(rows, covers):
        if cover["cover_days"] >= limit_days:
            continue
        if _already_proposed(db, user.organization_id, row.sku, row.location):
            continue
        qty = math.ceil(float(row.daily_usage) * COVER_TARGET_DAYS)
        price = pricing_service.price_item(db, user.organization_id, row.sku, qty)
        while price.line_total > config.AGENT_DRAFT_CAP and qty > 1:           # G3: hard cap on the draft value
            qty -= 1                                    # a smaller quantity may fall into a dearer price tier, so re-price
            price = pricing_service.price_item(db, user.organization_id, row.sku, qty)
        draft = {"sku": row.sku, "quantity": qty, "location": row.location, "cost_center_id": row.cost_center_id,
                 "unit_price": money_str(price.unit_price), "subtotal": money_str(price.line_total),
                 "cover_days": cover["cover_days"]}
        run.call("draft_requisition", draft, {"draft": draft},
                 f"{row.sku} at {row.location}: {row.on_hand} on hand, about {row.daily_usage} used a day = "
                 f"{cover['cover_days']} days of cover (policy limit {limit_days}). Draft for {qty} units, "
                 f"INR {money_str(price.line_total)} before GST.", confidence=0.90, sources=sources)


def reorder_rule(db: Session, user: AppUser) -> tuple[int, list[dict]]:
    """Ask the knowledge base (the same retrieval AI-B uses) for the reorder rule; read the number from the text."""
    hits = ai_b.retrieve(db, user, "consumables are reordered when stock cover falls below how many days")
    for h in hits[:3]:
        m = re.search(r"cover falls below (\d+) days", h["chunk"].chunk_text)
        if m:
            return int(m.group(1)), [{"document": h["doc"].title, "version": h["doc"].version,
                                      "section": h["chunk"].section}]
    return DEFAULT_REORDER_DAYS, []


def _already_proposed(db: Session, org_id: int, sku: str, location: str) -> bool:
    rows = db.scalars(select(AgentAction).where(AgentAction.organization_id == org_id,
                                                AgentAction.tool == "draft_requisition",
                                                AgentAction.status.in_(["PROPOSED", "EXECUTED"])))
    return any(r.input.get("sku") == sku and r.input.get("location") == location for r in rows)


def run_invoice_agent(run: Run) -> None:
    """For every invoice ON HOLD: read the (already computed) match result and draft a supplier query."""
    db, user = run.db, run.user
    held = db.scalars(select(Invoice).where(Invoice.organization_id == user.organization_id,
                                            Invoice.status == "ON_HOLD")).all()
    for inv in held:
        if _already_drafted(db, user.organization_id, inv.id):
            continue
        info = invoice_service.invoice_to_dict(db, inv)       # the same matching result the Finance screen shows
        run.call("read_invoice_hold", {"invoice_id": inv.id}, {"invoice": inv.invoice_no, "reason": info["hold_reason"]},
                 f"Read hold reason for {inv.invoice_no}")
        # G7: the message is built from structured fields only
        draft = (f"Dear {inv.supplier.name}, invoice {inv.invoice_no} against {inv.po.po_no} is on hold: "
                 f"{inv.hold_reason}. Please confirm the correct price or send a credit note.")
        run.call("draft_supplier_query", {"invoice_id": inv.id, "invoice_no": inv.invoice_no, "draft": draft},
                 {"draft": draft}, f"{inv.invoice_no} is on hold ({inv.variance_pct}% variance)", confidence=0.95,
                 sources=[{"document": "Invoicing, Payment Terms and Three-way Match Procedure", "section": "Three-way match"}])


def _already_drafted(db: Session, org_id: int, invoice_id: int) -> bool:
    rows = db.scalars(select(AgentAction).where(AgentAction.agent == "invoice_agent", AgentAction.organization_id == org_id,
                                                AgentAction.tool == "draft_supplier_query",
                                                AgentAction.status.in_(["PROPOSED", "EXECUTED"])))
    return any(r.input.get("invoice_id") == invoice_id for r in rows)


def run_approval_agent(run: Run) -> None:
    """Waiting 24 hours or more: send a reminder (no approval needed). Waiting 48 hours or more: propose an escalation."""
    db, user = run.db, run.user
    now = datetime.combine(config.BUSINESS_DATE, dtime(10, 0))        # the demo clock
    reqs = db.scalars(select(Requisition).where(Requisition.organization_id == user.organization_id,
                                                Requisition.status == "SUBMITTED")).all()
    waiting = []
    for r in reqs:
        hours = (now - r.submitted_at).total_seconds() / 3600 if r.submitted_at else 0
        step = next((s for s in r.steps if s.decision is None), None)
        if step and hours >= config.REMINDER_AFTER_HOURS:
            waiting.append((r, step, round(hours)))
    run.call("list_overdue_approvals", {}, {"requisitions": [w[0].req_no for w in waiting]},
             f"{len(waiting)} requisition(s) waiting {config.REMINDER_AFTER_HOURS} hours or more")
    for r, step, hours in waiting:
        run.call("send_reminder", {"requisition": r.req_no, "to": step.approver.name, "hours_waiting": hours},
                 {"sent_to": step.approver.name, "simulated": True},
                 f"{r.req_no} has waited {hours} hours for {step.approver.name} (reminder due at {config.REMINDER_AFTER_HOURS})")
        if hours >= config.ESCALATE_AFTER_HOURS:
            run.call("propose_escalation", {"requisition": r.req_no, "approver": step.approver.name, "hours_waiting": hours},
                     {"proposal": f"Escalate {r.req_no} because {step.approver.name} has not decided within "
                                  f"{config.ESCALATE_AFTER_HOURS} hours"},
                     f"{r.req_no} passed the {config.ESCALATE_AFTER_HOURS}-hour limit ({hours} hours)", confidence=0.85,
                     sources=[{"document": "Meridian Procurement Policy and Approval Matrix", "section": "Time limits"}])


def run_delivery_agent(run: Run) -> None:
    """A backorder whose revised date is later than the promised date has slipped: tell the requester, propose expedite."""
    db, user = run.db, run.user
    today = config.BUSINESS_DATE
    pos = db.scalars(select(PurchaseOrder).where(PurchaseOrder.organization_id == user.organization_id,
                                                 PurchaseOrder.status.in_(["ISSUED", "PARTLY_RECEIVED"]))).all()
    late = []
    for po in pos:
        got = po_service.received_by_line(db, po)
        for line in po.lines:
            back = line.qty_ordered - got.get(line.id, {"received": 0})["received"]
            slipped = line.revised_date and line.promised_date and line.revised_date > line.promised_date
            if back > 0 and (slipped or (line.promised_date and line.promised_date < today)):
                late.append((po, line, back))
    run.call("list_late_deliveries", {}, {"lines": [f"{p.po_no} {l.sku}" for p, l, _ in late]},
             f"{len(late)} late or slipped delivery line(s)")
    for po, line, back in late:
        requester = db.get(AppUser, db.get(Requisition, po.requisition_id).requester_id)
        run.call("notify_requester", {"po": po.po_no, "sku": line.sku, "to": requester.name},
                 {"sent_to": requester.name, "simulated": True},
                 f"{back} x {line.sku} on {po.po_no} promised {line.promised_date}, now expected {line.revised_date or 'unknown'}")
        run.call("propose_expedite", {"po": po.po_no, "sku": line.sku, "backorder": back},
                 {"proposal": f"Ask the supplier to expedite {back} x {line.sku} on {po.po_no}"},
                 f"Backorder on {po.po_no} slipped from {line.promised_date} to {line.revised_date}", confidence=0.80,
                 sources=[{"document": "Delivery and Goods Receipt Policy", "section": "Backorders and split deliveries"}])


AGENT_FUNCTIONS = {"reorder_agent": run_reorder_agent, "invoice_agent": run_invoice_agent,
                   "approval_agent": run_approval_agent, "delivery_agent": run_delivery_agent}
ROUTE_NAMES = {"reorder": "reorder_agent", "invoice": "invoice_agent", "approval": "approval_agent",
               "delivery": "delivery_agent"}


def orchestrate(db: Session, user: AppUser, goal: str) -> list[AgentAction]:
    """The orchestrator only ROUTES a goal to the right specialist and enforces the pause switch; it has no
    business tools of its own. goal = reorder | invoice | approval | delivery | all"""
    names = list(AGENT_FUNCTIONS) if goal == "all" else [ROUTE_NAMES.get(goal)]
    if None in names:
        raise BusinessRuleError("Unknown agent.")
    paused = paused_agents(db, user.organization_id)
    made = []
    for name in names:
        run = Run(db, user, name)
        if "ALL" in paused or name in paused:                                   # G8
            run._log("run", {"goal": goal}, {"error": "paused"}, "Blocked: an administrator paused this agent.",
                     "BLOCKED", "G8")
        else:
            AGENT_FUNCTIONS[name](run)
        made += run.made
    return made


def demo_blocked(db: Session, user: AppUser) -> AgentAction:
    """Show guardrail G4: pretend the approval agent tries to approve a requisition."""
    run = Run(db, user, "approval_agent")
    return run.call("approve_requisition", {"requisition": "REQ-2026-0460"}, {}, "")


# ---------------------------------------------------------------- human decision on a proposal
def decide(db: Session, user: AppUser, action_id: int, approve: bool) -> AgentAction:
    row = db.scalars(select(AgentAction).where(AgentAction.id == action_id,
                                               AgentAction.organization_id == user.organization_id)).first()
    if not row:
        raise NotFound("Action not found.")
    if row.status != "PROPOSED":
        raise Conflict("This action has already been decided.")
    row.approver_id = user.id
    if not approve:
        row.status = "REJECTED"
    else:
        row.status = "EXECUTED"
        row.output = {**row.output, **_execute(db, user, row)}
    audit(db, user.organization_id, user.id, "AGENT_ACTION_" + row.status, "agent_action", row.id, row.tool)
    return row


def _execute(db: Session, manager: AppUser, row: AgentAction) -> dict:
    """What happens AFTER a person approved the proposal. Nothing here approves money: a drafted requisition is
    submitted into the normal approval route like any other."""
    if row.tool == "draft_requisition":
        d = row.input
        cc = db.get(CostCenter, d["cost_center_id"])
        buyer = db.scalars(select(AppUser).where(AppUser.organization_id == manager.organization_id,
                                                 AppUser.role == "BUYER", AppUser.cost_center_id == cc.id)).first()
        if buyer is None:
            raise BusinessRuleError("No buyer is assigned to this cost center, so the draft cannot be created.")
        req = requisition_service.create_draft(db, buyer, cc.id, [(d["sku"], d["quantity"])], d["location"],
                                               f"Auto-drafted by the Reorder agent ({d['cover_days']} days of cover). "
                                               f"Approved by {manager.name}.")
        requisition_service.submit(db, buyer, req.id)      # follows the normal approval matrix
        return {"requisition": req.req_no, "requisition_status": req.status}
    return {"sent": True, "simulated": True}               # supplier query / escalation / expedite: no real email in this demo


def to_dict(a: AgentAction) -> dict:
    return {"id": a.id, "agent": a.agent, "tool": a.tool, "input": a.input, "output": a.output, "reason": a.reason,
            "status": a.status, "guardrail": a.guardrail_id, "confidence": float(a.confidence) if a.confidence is not None else None,
            "sources": a.sources or [], "approver_id": a.approver_id, "created_at": a.created_at.isoformat()}
