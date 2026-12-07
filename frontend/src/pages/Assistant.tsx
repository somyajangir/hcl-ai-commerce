import { FormEvent, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useAuth } from "../auth";
import { api } from "../api";
import { inr } from "../format";
import { Badge, Button, Card, ErrorBox, Notice, PageHeader, useAction } from "../ui";

const EXAMPLES = [
  "We are setting up a 20-seat delivery center in Pune. Every seat needs a laptop, monitor, dock and chair. Budget is INR 16 lakh before GST and we need everything by 16 December.",
  "Add 20 headsets under INR 3,000 each.",
  "Order 50 laptops for new joiners at no more than INR 50,000 each.",
  "Order paper for the Pune office.",
];

export default function Assistant() {
  const [text, setText] = useState("");
  const [res, setRes] = useState<any>(null);
  const { busy, error, run } = useAction();
  const nav = useNavigate();
  const { me } = useAuth();
  const [ccId, setCcId] = useState<number | "">(me?.cost_center_id ?? "");
  const [location, setLocation] = useState("");
  const [quoteMsg, setQuoteMsg] = useState("");

  const ask = (msg: string) => { setText(msg); run(async () => setRes(await api.post("/ai/assistant", { message: msg }))); };
  const submit = (e: FormEvent) => { e.preventDefault(); ask(text); };

  // "Add all to requisition": the server makes a DRAFT requisition and looks the prices up again from the contract
  // (a price shown here is never trusted). The buyer then reviews and submits it on the Requisitions page.
  const addAll = () => run(async () => {
    const lines = res.recommendations.filter((r: any) => !r.flags.includes("ABOVE_LIMIT")).map((r: any) => ({ sku: r.sku, quantity: r.quantity }));
    const req = await api.post("/ai/assistant/requisition", {
      lines, cost_center_id: ccId, delivery_location: location, justification: `Created from the buying assistant: ${text}`.slice(0, 480),
    });
    nav(`/requisitions/${req.id}`);
  });

  return (
    <>
      <PageHeader title="Buying Assistant" subtitle="Describe what you need in plain language. The AI understands the request; prices, stock and budget come from your contract catalogue." />
      <form onSubmit={submit} className="mb-3 flex gap-2">
        <input className="input" placeholder="e.g. I need a 20-seat office setup, budget 16 lakh" value={text} onChange={(e) => setText(e.target.value)} aria-label="What do you need?" />
        <Button type="submit" loading={busy}>Find items</Button>
      </form>
      <div className="mb-6 flex flex-wrap gap-2 text-xs">
        {EXAMPLES.map((e) => <button key={e} className="rounded-full border border-slate-300 bg-white px-3 py-1 text-slate-600 hover:bg-indigo-50" onClick={() => ask(e)}>{e}</button>)}
      </div>
      <ErrorBox error={error} />

      {res && (
        <div className="space-y-4">
          <Card>
            <p className="text-sm text-slate-500">I understood</p>
            <p className="font-medium">{res.interpretedRequirement}</p>
            {res.notes && <Notice tone="warn">{res.notes}</Notice>}
            <p className="mt-1 text-xs text-slate-500">{res.llmUsed ? "Understood by the AI model." : "Understood by built-in rules (no AI model connected)."}</p>
          </Card>

          {quoteMsg && <Notice tone="success">{quoteMsg}</Notice>}
          {res.blocked && <Notice tone="warn"><b>Blocked by guardrail {res.guardrail}.</b> {res.clarifyingQuestion}</Notice>}
          {res.clarifyingQuestion && !res.blocked && <Notice tone="info"><b>One question: </b>{res.clarifyingQuestion}</Notice>}
          {res.options?.length > 0 && (
            <Card>
              <p className="text-sm font-medium">Matching products on your contract (price for 1 unit)</p>
              <ul className="mt-2 space-y-1 text-sm">
                {res.options.map((o: any) => (
                  <li key={o.sku}>{o.productName} <span className="text-slate-500">({o.sku})</span>: <b>{inr(o.unitPrice)}</b> · {o.availability}</li>
                ))}
              </ul>
              <p className="mt-2 text-xs text-slate-500">Tell me the quantity and I will price the order.</p>
            </Card>
          )}

          <div className="grid gap-4 md:grid-cols-2">
            {res.recommendations.map((r: any) => (
              <Card key={r.sku} className={r.flags.includes("ABOVE_LIMIT") ? "border-red-200" : ""}>
                <div className="flex items-start justify-between gap-2">
                  <div><p className="font-medium">{r.productName}</p><p className="text-xs text-slate-500">{r.sku} · lead time {r.leadTimeDays} days</p></div>
                  <div className="flex flex-col items-end gap-1"><Badge value={r.availability} />{r.flags.includes("ABOVE_LIMIT") && <Badge value="ABOVE_LIMIT" text="Above your limit" />}</div>
                </div>
                <p className="mt-2 text-sm text-slate-700">{r.reason}</p>
                <p className="mt-2 text-sm">{r.quantity} × {inr(r.unitPrice)} = <b>{inr(r.lineTotal)}</b></p>
                {r.note && <p className="mt-1 text-xs text-amber-800">{r.note}</p>}
                {r.flags.includes("ABOVE_LIMIT") && <button className="mt-2 text-xs text-indigo-700 underline" onClick={() => run(async () => { const q = await api.post("/quotes", { sku: r.sku, description: r.productName, quantity: r.quantity, note: "Requested from the buying assistant" }); setQuoteMsg(q.message); })}>Request a quote</button>}
                {r.alternatives?.length > 0 && <p className="mt-2 text-xs text-slate-500">Alternatives: {r.alternatives.map((a: any) => `${a.productName} (${inr(a.unitPrice)})`).join("; ")}</p>}
              </Card>
            ))}
          </div>

          {res.recommendations.length > 0 && (
            <Card>
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <p>Order subtotal (excluding GST): <b>{inr(res.orderSubtotal)}</b></p>
                  {res.withinBudget !== null && res.budget && (
                    <p className={`text-sm ${res.withinBudget ? "text-emerald-700" : "text-red-700"}`}>
                      {res.withinBudget ? `Within your budget of ${inr(res.budget)} (${inr(res.budgetHeadroom)} to spare)` : `Over your budget of ${inr(res.budget)} by ${inr(-res.budgetHeadroom)}`}
                    </p>
                  )}
                  {res.withinBudget === null && <p className="text-sm text-slate-500">No budget was mentioned, so no budget comparison is shown.</p>}
                </div>
              </div>
              <div className="mt-3 flex flex-wrap items-end gap-3">
                <label className="text-sm">Cost center<select className="input mt-1" value={ccId} onChange={(e) => setCcId(Number(e.target.value))}>
                  <option value="">Choose…</option>{me?.cost_centers.map((c) => <option key={c.id} value={c.id}>{c.code} (left {inr(c.remaining)})</option>)}</select></label>
                <label className="text-sm">Delivery location<input className="input mt-1" value={location} onChange={(e) => setLocation(e.target.value)} placeholder="e.g. Pune Delivery Center" /></label>
                <Button onClick={addAll} loading={busy} disabled={!ccId}>Add all to requisition</Button>
              </div>
              <p className="mt-2 text-xs text-slate-500">Items above your limit are never added to the subtotal or the requisition. Nothing is ordered until you submit the draft. You can <Link className="underline" to="/catalogue">browse the catalogue</Link> instead.</p>
            </Card>
          )}
        </div>
      )}
    </>
  );
}
