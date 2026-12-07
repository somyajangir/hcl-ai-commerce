import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { fmtDateTime, inr } from "../format";
import { Badge, Button, Card, Empty, ErrorBox, Field, Loading, Notice, PageHeader, useAction, useLoad } from "../ui";

export default function Approvals() {
  const [tab, setTab] = useState<"pending" | "all">("pending");
  const { data, error, loading, reload } = useLoad(() => api.get(`/approvals?status=${tab}`), [tab]);
  return (
    <>
      <PageHeader title="Approvals" subtitle="Requisitions waiting for your decision. Only the next step in the chain can be decided."
        actions={<>
          <Button variant={tab === "pending" ? "primary" : "secondary"} onClick={() => setTab("pending")}>Waiting</Button>
          <Button variant={tab === "all" ? "primary" : "secondary"} onClick={() => setTab("all")}>History</Button>
        </>} />
      <ErrorBox error={error} />
      {loading && <Loading />}
      {data && data.length === 0 && <Empty title="Nothing to approve" hint="You are all caught up." />}
      <div className="space-y-4">{(data ?? []).map((a: any) => <ApprovalCard key={a.step_id} a={a} onDone={reload} />)}</div>
    </>
  );
}

function ApprovalCard({ a, onDone }: { a: any; onDone: () => void }) {
  const [comment, setComment] = useState("");
  const action = useAction();
  const decide = (decision: string) => action.run(async () => { await api.post(`/approvals/${a.step_id}/decision`, { decision, comment }); onDone(); });
  const c = a.checks;
  const Check = ({ ok, text }: { ok: boolean; text: string }) => <li className={ok ? "text-emerald-700" : "text-red-700"}>{ok ? "✔" : "✖"} {text}</li>;

  return (
    <Card>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <Link to={`/requisitions/${a.requisition_id}`} className="font-semibold text-indigo-700 underline">{a.req_no}</Link>
          <p className="text-sm text-slate-600">{a.requester} · {a.cost_center} · step {a.step_no} of {a.of_steps} ({a.level.replace("_", " ").toLowerCase()})</p>
          <p className="text-xs text-slate-500">Submitted {fmtDateTime(a.submitted_at)} · value {inr(a.subtotal)} (excluding GST)</p>
          {a.actionable && (
            <p className={`mt-1 text-xs font-medium ${a.overdue ? "text-red-700" : a.reminder_due ? "text-amber-700" : "text-slate-500"}`}>
              Waiting {a.waiting_hours} hours{a.overdue ? " · OVERDUE (limit 48 hours)" : a.reminder_due ? " · reminder due (24 hours)" : ""}
            </p>
          )}
        </div>
        <Badge value={a.decision ?? (a.actionable ? "SUBMITTED" : a.status)} text={a.decision ? undefined : a.actionable ? "Your turn" : undefined} />
      </div>
      <ul className="mt-3 space-y-0.5 text-sm">
        <Check ok={c.budget_ok} text={`Budget: remaining ${inr(c.budget_remaining)}, after this order ${inr(c.budget_after)}`} />
        <Check ok={c.all_on_contract} text={c.all_on_contract ? "All items on contract" : "Contains off-contract items"} />
        <Check ok={c.delivery_ok} text={c.delivery_ok ? "Delivery fits the required-by date" : "Lead time may miss the required-by date"} />
      </ul>
      {c.possible_duplicates.length > 0 && <Notice tone="warn">Possible duplicate of {c.possible_duplicates.join(", ")} (same items, same cost center).</Notice>}
      {a.actionable && (
        <div className="mt-4 space-y-3">
          <Field label="Comment" hint="Required if you reject or send back"><textarea className="input" rows={2} value={comment} onChange={(e) => setComment(e.target.value)} /></Field>
          <ErrorBox error={action.error} />
          <div className="flex flex-wrap gap-2">
            <Button onClick={() => decide("APPROVED")} loading={action.busy}>Approve</Button>
            <Button variant="secondary" onClick={() => decide("CHANGES_REQUESTED")} disabled={action.busy || !comment.trim()}>Send back</Button>
            <Button variant="danger" onClick={() => decide("REJECTED")} disabled={action.busy || !comment.trim()}>Reject</Button>
          </div>
        </div>
      )}
    </Card>
  );
}
