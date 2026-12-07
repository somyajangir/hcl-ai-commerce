import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { useAuth } from "../auth";
import { fmtDate, inr, label } from "../format";
import { Badge, Button, Card, Empty, ErrorBox, Loading, Notice, PageHeader, useAction, useLoad } from "../ui";

export default function Invoices() {
  const [filter, setFilter] = useState("");
  const { data, error, loading, reload } = useLoad(() => api.get(`/invoices?status=${filter}`), [filter]);
  const tiles: [string, string][] = [["MATCHED", "Matched"], ["MATCHED_PARTIAL", "Matched (partial)"], ["ON_HOLD", "On hold"], ["PAID", "Paid"]];
  return (
    <>
      <PageHeader title="Invoices" subtitle="Each invoice is compared with the purchase order and the goods received (three-way match). Payments are SANDBOX only." />
      {data && (
        <div className="mb-4 grid gap-3 md:grid-cols-4">
          <Tile title="Open invoices" value={inr(data.summary.open_amount)} />
          <Tile title="Ready to pay" value={inr(data.summary.ready_amount)} tone="text-emerald-700" />
          <Tile title="On hold" value={inr(data.summary.hold_amount)} tone="text-red-700" />
          <Tile title="Next due date" value={data.summary.next_due ? fmtDate(data.summary.next_due) : "—"} />
        </div>
      )}
      <div className="mb-6 flex flex-wrap gap-2 text-sm">
        {tiles.map(([k, t]) => (
          <button key={k} onClick={() => setFilter(filter === k ? "" : k)}
            className={`rounded-full border px-3 py-1 ${filter === k ? "border-indigo-500 bg-indigo-50 text-indigo-800" : "border-slate-300 bg-white text-slate-600"}`}>
            {t}: <b>{data?.summary?.[k] ?? "–"}</b>
          </button>
        ))}
      </div>
      <ErrorBox error={error} />
      {loading && <Loading />}
      {data && data.items.length === 0 && <Empty title="No invoices" hint={filter ? "Clear the filter to see all invoices." : undefined} />}
      <div className="space-y-4">{(data?.items ?? []).map((i: any) => <InvoiceCard key={i.id} inv={i} onDone={reload} />)}</div>
    </>
  );
}

function Tile({ title, value, tone = "text-slate-900" }: { title: string; value: string; tone?: string }) {
  return <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm"><p className="text-sm text-slate-500">{title}</p><p className={`text-xl font-semibold ${tone}`}>{value}</p></div>;
}

function InvoiceCard({ inv, onDone }: { inv: any; onDone: () => void }) {
  const { me } = useAuth();
  const [note, setNote] = useState("");
  const action = useAction();
  const call = (path: string, body?: object) => action.run(async () => { await api.post(`/invoices/${inv.id}/${path}`, body); onDone(); });
  const isController = me?.approver_level === "FINANCE_CONTROLLER";
  return (
    <Card>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <p className="font-semibold">{inv.invoice_no} <span className="font-normal text-slate-500">· {inv.supplier}</span></p>
          <p className="text-sm text-slate-600">Against <Link className="text-indigo-700 underline" to={`/purchase-orders/${inv.po_id}`}>{inv.po_no}</Link> · issued {fmtDate(inv.issue_date)} · due {fmtDate(inv.due_date)}</p>
        </div>
        <div className="text-right"><p className="text-lg font-semibold">{inr(inv.amount)}</p><Badge value={inv.status} /></div>
      </div>
      <table className="mt-3 w-full text-sm">
        <thead><tr className="text-left text-xs uppercase text-slate-500"><th>Item</th><th>Qty billed</th><th>PO price</th><th>Invoice price</th></tr></thead>
        <tbody>{inv.lines.map((l: any) => <tr key={l.sku}><td>{l.sku}</td><td>{l.quantity}</td><td>{inr(l.po_price)}</td><td className={l.po_price !== l.invoice_price ? "font-medium text-red-700" : ""}>{inr(l.invoice_price)}</td></tr>)}</tbody>
      </table>
      {Number(inv.variance_pct) > 0 && <p className="mt-2 text-sm text-slate-600">Price variance +{inv.variance_pct}% ({inr(inv.variance_amount)}). Tolerance is 1%.</p>}
      {inv.status === "ON_HOLD" && (
        <Notice tone="warn"><b>Held: </b>{inv.hold_reason}<br /><span className="text-xs">Rule: an invoice price more than 1% above the PO price cannot be released; billing more than was received is also held.</span></Notice>
      )}
      {inv.resolution_note && <p className="mt-2 text-sm text-slate-600">Note: {inv.resolution_note}</p>}
      <ErrorBox error={action.error} />
      <div className="mt-3 flex flex-wrap items-center gap-2">
        {(inv.status === "MATCHED" || inv.status === "MATCHED_PARTIAL") && <Button onClick={() => call("release")} loading={action.busy}>Release payment (sandbox)</Button>}
        {inv.status === "ON_HOLD" && (<>
          <input className="input max-w-xs" placeholder="Note (optional)" value={note} onChange={(e) => setNote(e.target.value)} />
          <Button variant="secondary" onClick={() => call("resolve", { action: "QUERY_SUPPLIER", note })} disabled={action.busy}>Query supplier</Button>
          <Button variant="secondary" onClick={() => call("resolve", { action: "REQUEST_CREDIT_NOTE", note })} disabled={action.busy}>Request credit note</Button>
          {isController && inv.hold_reason.startsWith("Price variance") && <Button variant="danger" onClick={() => call("resolve", { action: "ACCEPT_VARIANCE", note })} disabled={action.busy}>Accept variance</Button>}
        </>)}
        {inv.status === "PAID" && <span className="text-sm text-emerald-700">{label("paid")} (sandbox, no real money moved)</span>}
      </div>
    </Card>
  );
}
