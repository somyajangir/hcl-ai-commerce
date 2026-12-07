"""AI endpoints: buying assistant (AI-A), knowledge assistant (AI-B), knowledge documents, agents (AI-C)."""
from datetime import date

from fastapi import APIRouter, Depends, File, Form, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai import agents, ai_a, ai_b, guardrails
from app.deps import get_current_user, get_db, require_roles
from app.errors import BusinessRuleError, NotFound
from app.models import AgentAction, KnowledgeDocument
from app.schemas import AskIn, AssistantIn
from app.services import requisition_service
from app.services.repo import audit

router = APIRouter(prefix="/api", tags=["ai"])


# ---------------------------------------------------------------- AI-A: buying assistant
@router.post("/ai/assistant")
def assistant(body: AssistantIn, user=Depends(get_current_user), db: Session = Depends(get_db)):
    guardrails.check_access(db, user, "AI-A")        # role + daily limit (token budget)
    out = ai_a.run(db, user, body.message, body.cost_center_id)
    db.commit()
    return out


class LineIn(BaseModel):
    sku: str
    quantity: int = Field(ge=1, le=100000)


class ToRequisitionIn(BaseModel):
    lines: list[LineIn] = Field(min_length=1, max_length=50)
    cost_center_id: int
    delivery_location: str = Field(default="", max_length=200)
    required_by: date | None = None
    justification: str = Field(default="Created from the buying assistant", max_length=500)


@router.post("/ai/assistant/requisition", status_code=201)
def assistant_to_requisition(body: ToRequisitionIn, user=Depends(require_roles("BUYER")), db: Session = Depends(get_db)):
    """'Add all to requisition': makes a DRAFT requisition. Prices are looked up again from the contract here,
    so a number shown by the assistant is never trusted. The buyer still has to review and submit it."""
    req = requisition_service.create_draft(db, user, body.cost_center_id, [(l.sku, l.quantity) for l in body.lines],
                                           body.delivery_location, body.justification, body.required_by)
    db.commit()
    return requisition_service.to_dict(db, req)


# ---------------------------------------------------------------- AI-B: knowledge assistant
@router.post("/ai/knowledge/ask")
def ask(body: AskIn, user=Depends(get_current_user), db: Session = Depends(get_db)):
    guardrails.check_access(db, user, "AI-B")
    out = ai_b.ask(db, user, body.question, body.history, body.doc_type)
    db.commit()
    return out


class DocumentIn(BaseModel):
    markdown: str  # full text including the --- front matter block


def _doc_dict(d: KnowledgeDocument) -> dict:
    return {"id": d.id, "title": d.title, "doc_type": d.doc_type, "version": d.version,
            "effective_date": str(d.effective_date), "expiry_date": str(d.expiry_date) if d.expiry_date else None,
            "audience": d.audience, "scope": "All companies" if d.organization_id is None else "Your company",
            "source_file": d.source_file, "chunks": len(d.chunks),
            "embedding_model": d.chunks[0].embedding_model if d.chunks else ""}


@router.get("/knowledge/documents")
def list_documents(user=Depends(require_roles("ADMIN")), db: Session = Depends(get_db)):
    docs = db.scalars(select(KnowledgeDocument).order_by(KnowledgeDocument.title, KnowledgeDocument.version)).all()
    # an admin only sees global documents and their own company's
    return [_doc_dict(d) for d in docs if d.organization_id in (None, user.organization_id)]


@router.post("/knowledge/documents", status_code=201)
def upload_document(body: DocumentIn, user=Depends(require_roles("ADMIN")), db: Session = Depends(get_db)):
    try:
        meta, text = ai_b.parse_markdown(body.markdown)
        doc = ai_b.ingest(db, meta, text, user.organization_id, "uploaded")  # uploads are scoped to the admin's company
    except (ValueError, KeyError) as err:
        raise BusinessRuleError(f"Could not read the document: {err}")
    audit(db, user.organization_id, user.id, "DOCUMENT_UPLOADED", "knowledge_document", doc.id, doc.title)
    db.commit()
    return _doc_dict(doc)


@router.post("/knowledge/documents/upload", status_code=201)
async def upload_file(file: UploadFile = File(...), title: str = Form(""), doc_type: str = Form("POLICY"),
                      version: str = Form("1"), effective_date: str = Form(""), audience: str = Form("BUYER,APPROVER,FINANCE"),
                      user=Depends(require_roles("ADMIN")), db: Session = Depends(get_db)):
    """Upload a .md file (metadata in its front matter) or a .pdf file (metadata from the form fields)."""
    raw = await file.read()
    if len(raw) > 2_000_000:
        raise BusinessRuleError("The file is larger than 2 MB.")
    name = (file.filename or "").lower()
    try:
        if name.endswith(".pdf"):
            body = ai_b.pdf_to_markdown(ai_b.extract_pdf_text(raw))
            meta = {"title": title or file.filename, "doc_type": doc_type, "version": version,
                    "effective_date": effective_date or str(date.today()), "audience": audience}
        elif name.endswith(".md"):
            meta, body = ai_b.parse_markdown(raw.decode("utf-8"))
        else:
            raise BusinessRuleError("Only .md and .pdf files are accepted.")
        doc = ai_b.ingest(db, meta, body, user.organization_id, file.filename or "upload")
    except (ValueError, KeyError, UnicodeDecodeError) as err:
        raise BusinessRuleError(f"Could not read the document: {err}")
    audit(db, user.organization_id, user.id, "DOCUMENT_UPLOADED", "knowledge_document", doc.id, doc.title)
    db.commit()
    return _doc_dict(doc)


@router.post("/knowledge/documents/{doc_id}/reindex")
def reindex_document(doc_id: int, user=Depends(require_roles("ADMIN")), db: Session = Depends(get_db)):
    doc = db.get(KnowledgeDocument, doc_id)
    if not doc or doc.organization_id != user.organization_id:      # shared (all-company) documents are managed by staff
        raise NotFound("Document not found.")
    ai_b.reindex(db, doc)
    audit(db, user.organization_id, user.id, "DOCUMENT_REINDEXED", "knowledge_document", doc.id, doc.title)
    db.commit()
    return _doc_dict(doc)


# ---------------------------------------------------------------- AI-C: agents (managers and admins only)
MANAGERS = ("MANAGER", "ADMIN")


@router.post("/agents/run/{agent}")
def run_agent(agent: str, user=Depends(require_roles(*MANAGERS)), db: Session = Depends(get_db)):
    made = [agents.demo_blocked(db, user)] if agent == "blocked-demo" else agents.orchestrate(db, user, agent)
    db.commit()
    return [agents.to_dict(a) for a in made]


@router.get("/agents/actions")
def list_actions(status: str = "", user=Depends(require_roles(*MANAGERS)), db: Session = Depends(get_db)):
    q = select(AgentAction).where(AgentAction.organization_id == user.organization_id)
    if status:
        q = q.where(AgentAction.status == status.upper())
    rows = db.scalars(q.order_by(AgentAction.id.desc()).limit(100)).all()
    return [agents.to_dict(a) for a in rows]


class ActionDecisionIn(BaseModel):
    approve: bool


@router.post("/agents/actions/{action_id}/decision")
def decide_action(action_id: int, body: ActionDecisionIn, user=Depends(require_roles(*MANAGERS)),
                  db: Session = Depends(get_db)):
    row = agents.decide(db, user, action_id, body.approve)
    db.commit()
    return agents.to_dict(row)


class PauseIn(BaseModel):
    agent: str = "ALL"            # ALL or one of reorder_agent / invoice_agent / approval_agent / delivery_agent
    paused: bool


@router.get("/agents/status")
def agent_status(user=Depends(require_roles(*MANAGERS)), db: Session = Depends(get_db)):
    return {"agents": list(agents.ALLOWED_TOOLS), "paused": agents.paused_agents(db, user.organization_id)}


@router.post("/agents/pause")
def pause_agents(body: PauseIn, user=Depends(require_roles(*MANAGERS)), db: Session = Depends(get_db)):
    """Kill switch (G8)."""
    agents.set_paused(db, user, body.agent, body.paused)
    db.commit()
    return {"paused": agents.paused_agents(db, user.organization_id)}
