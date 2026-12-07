import { api } from "../api";
import { fmtDateTime, inr } from "../format";
import { Badge, Button, Card, Empty, ErrorBox, Loading, Notice, PageHeader, useAction, useLoad } from "../ui";

const AGENTS: [string, string][] = [["reorder", "Reorder agent"], ["approval", "Approval agent"], ["invoice", "Invoice agent"], ["delivery", "Delivery agent"]];
const GUARDRAILS = [
  ["G1", "Least privilege: each agent has an allow-list of tools"], ["G2", "Human approval for anything that creates, contacts or spends"],
  ["G3", "Hard limits: draft ≤ ₹1,00,000, 6 steps, 15 seconds"], ["G4", "Never approve, reject, release or pay"],
  ["G5", "Every action stores its reason, inputs, sources and confidence"], ["G6", "Audit trail: every call is logged"],
  ["G7", "Text from invoices and documents is data, never instructions"], ["G8", "Kill switch to pause one or all agents"],
];

export default function Agents() {
  const { data, error, loading, reload } = useLoad(() => api.get("/agents/actions"));
  const status = useLoad(() => api.get("/agents/status"));
  const action = useAction();
  const run = (path: string) => action.run(async () => { await api.post(path); reload(); });
  const decide = (id: number, approve: boolean) => action.run(async () => { await api.post(`/agents/actions/${id}/decision`, { approve }); reload(); });
  const paused: string[] = status.data?.paused ?? [];
  const allPaused = paused.includes("ALL");
  const pause = (agent: string, value: boolean) => action.run(async () => { await api.post("/agents/pause", { agent, paused: value }); status.reload(); });
  const pending = (data ?? []).filter((a: any) => a.status === "PROPOSED");

  return (
    <>
      <PageHeader title="Agent Console" subtitle="Optional AI agents. They only propose; a person approves. They can never approve, reject, release or pay anything."
        actions={<Button variant={allPaused ? "primary" : "danger"} onClick={() => pause("ALL", !allPaused)} disabled={action.busy}>{allPaused ? "Resume all agents" : "Pause all agents"}</Button>} />
      <Notice tone="info">Messages and reminders are SIMULATED: approving a proposal marks it as sent, but no email leaves this demo.</Notice>
      {allPaused && <Notice tone="warn">All agents are paused (kill switch G8). Runs are refused until you resume them.</Notice>}
      <div className="mb-6 flex flex-wrap gap-2">
        {AGENTS.map(([key, name]) => <Button key={key} variant={key === "reorder" ? "primary" : "secondary"} onClick={() => run(`/agents/run/${key}`)} disabled={action.busy}>Run {name.toLowerCase()}</Button>)}
        <Button variant="ghost" onClick={() => run("/agents/run/blocked-demo")} disabled={action.busy}>Demo: agent tries to approve</Button>
      </div>
      <ErrorBox error={action.error ?? error} />

      <h2 className="mb-2 font-semibold">Waiting for your approval ({pending.length})</h2>
      {pending.length === 0 && <Empty title="Nothing waiting" hint="Run an agent above. Its proposals appear here." />}
      <div className="mb-8 space-y-3">{pending.map((a: any) => <ActionCard key={a.id} a={a} decide={decide} busy={action.busy} />)}</div>

      <h2 className="mb-2 font-semibold">Activity timeline (audit trail)</h2>
      {loading && <Loading />}
      {data && data.length === 0 && <Empty title="No agent activity yet" />}
      <div className="space-y-3">{(data ?? []).filter((a: any) => a.status !== "PROPOSED").map((a: any) => <ActionCard key={a.id} a={a} decide={decide} busy={action.busy} />)}</div>

      <details className="mt-8 rounded-lg border border-slate-200 bg-white p-4 text-sm">
        <summary className="cursor-pointer font-medium">Guardrails G1 to G8</summary>
        <ul className="mt-2 space-y-1 text-slate-600">{GUARDRAILS.map(([id, t]) => <li key={id}><b>{id}</b> {t}</li>)}</ul>
        <p className="mt-3 text-xs text-slate-500">Paused agents: {paused.length ? paused.join(", ") : "none"}. Pause one agent: <button className="underline" onClick={() => pause("reorder_agent", !paused.includes("reorder_agent"))}>toggle reorder agent</button></p>
      </details>
    </>
  );
}

function ActionCard({ a, decide, busy }: { a: any; decide: (id: number, approve: boolean) => void; busy: boolean }) {
  const draft = a.input?.draft ?? a.output?.draft;
  return (
    <Card>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div><p className="font-medium">{a.agent.replace("_", " ")} · <code className="text-sm">{a.tool}</code></p><p className="text-xs text-slate-500">{fmtDateTime(a.created_at)}{a.confidence !== null && ` · confidence ${a.confidence}`}</p></div>
        <div className="flex items-center gap-2">{a.guardrail && <Badge value="BLOCKED" text={`Guardrail ${a.guardrail}`} />}<Badge value={a.status} /></div>
      </div>
      <p className="mt-2 text-sm text-slate-700">{a.reason}</p>
      {a.tool === "draft_requisition" && a.input?.sku && (
        <p className="mt-2 rounded bg-slate-50 p-3 text-sm">Draft requisition: <b>{a.input.quantity} × {a.input.sku}</b> at {inr(a.input.unit_price)} = <b>{inr(a.input.subtotal)}</b> (excluding GST) for {a.input.location}.
          {a.output?.requisition && <> Created <b>{a.output.requisition}</b> and submitted it into the normal approval route.</>}</p>
      )}
      {typeof draft === "string" && <pre className="mt-2 whitespace-pre-wrap rounded bg-slate-50 p-3 text-sm">{draft}</pre>}
      {a.output?.proposal && <p className="mt-2 rounded bg-slate-50 p-3 text-sm">{a.output.proposal}</p>}
      {a.sources?.length > 0 && <p className="mt-2 text-xs text-slate-500">Sources: {a.sources.map((s: any) => `${s.document}${s.version ? ` v${s.version}` : ""} · ${s.section}`).join("; ")}</p>}
      {a.status === "PROPOSED" && (
        <div className="mt-3 flex gap-2"><Button onClick={() => decide(a.id, true)} disabled={busy}>Approve</Button><Button variant="secondary" onClick={() => decide(a.id, false)} disabled={busy}>Reject</Button></div>
      )}
    </Card>
  );
}
