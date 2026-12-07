import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "../api";
import { useAuth } from "../auth";
import { fmtDate, fmtDateTime, inr } from "../format";
import { Badge, Button, Card, Empty, ErrorBox, Loading, Notice, PageHeader, Table, useAction, useLoad } from "../ui";

export default function PurchaseOrders() {
  const { id } = useParams();
  return id ? <Detail id={id} /> : <List />;
}

function List() {
  const { data, error, loading } = useLoad(() => api.get("/purchase-orders"));
  return (
    <>
      <PageHeader title="Purchase orders" subtitle="Formal orders sent to suppliers after approval." />
      <ErrorBox error={error} />
      {loading && <Loading />}
      {data && data.length === 0 && <Empty title="No purchase orders yet" hint="They appear when a requisition is fully approved." />}
      {data && data.length > 0 && (
        <Table head={["PO number", "Supplier", "Status", "Issued", "Total", ""]}>
          {data.map((p: any) => (
            <tr key={p.id} className="hover:bg-slate-50">
              <td className="px-4 py-2.5 font-medium">{p.po_no}</td><td className="px-4 py-2.5">{p.supplier}</td>
              <td className="px-4 py-2.5"><Badge value={p.status} /></td><td className="px-4 py-2.5">{fmtDate(p.issue_date)}</td>
              <td className="px-4 py-2.5">{inr(p.total)}</td>
              <td className="px-4 py-2.5 text-right"><Link className="text-indigo-700 underline" to={`/purchase-orders/${p.id}`}>Open</Link></td>
            </tr>
          ))}
        </Table>
      )}
    </>
  );
}

function Detail({ id }: { id: string }) {
  const { me } = useAuth();
  const { data: po, error, loading, reload } = useLoad(() => api.get(`/purchase-orders/${id}`), [id]);
  const [recv, setRecv] = useState<Record<number, { got: number; bad: number }>>({});
  const action = useAction();
  if (loading && !po) return <Loading />;
  if (error && !po) return <ErrorBox error={error} />;
  if (!po) return null;
  const canReceive = (me?.role === "BUYER" || me?.role === "ADMIN") && !["RECEIVED", "CLOSED", "CANCELED"].includes(po.status);

  const record = () => action.run(async () => {
    const lines = Object.entries(recv).map(([po_line_id, v]) => ({ po_line_id: Number(po_line_id), qty_received: v.got || 0, qty_damaged: v.bad || 0 }));
    await api.post(`/purchase-orders/${id}/receipts`, { lines });
    setRecv({});
    reload();
  });

  return (
    <>
      <PageHeader title={po.po_no} subtitle={`${po.supplier} · issued ${fmtDate(po.issue_date)} · payment Net ${po.payment_terms_days}`} actions={<Badge value={po.status} />} />
      <Table head={["Item", "Ordered", "Received", "Damaged", "Backorder", "Unit price", "Promised"]}>
        {po.lines.map((l: any) => (
          <tr key={l.id}>
            <td className="px-4 py-2.5"><p className="font-medium">{l.name}</p><p className="text-xs text-slate-500">{l.sku}</p></td>
            <td className="px-4 py-2.5">{l.qty_ordered}</td><td className="px-4 py-2.5">{l.qty_received}</td><td className="px-4 py-2.5">{l.qty_damaged}</td>
            <td className="px-4 py-2.5">{l.backorder > 0 ? <span className="text-amber-700">{l.backorder}</span> : 0}</td>
            <td className="px-4 py-2.5">{inr(l.unit_price)}</td>
            <td className="px-4 py-2.5">{l.revised_date ? <span className="text-red-700">Delayed to {fmtDate(l.revised_date)}</span> : fmtDate(l.promised_date)}</td>
          </tr>
        ))}
      </Table>
      <p className="mt-2 text-right text-sm">Subtotal {inr(po.subtotal)} · GST {inr(po.gst)} · <b>Total {inr(po.total)}</b></p>

      {canReceive && (
        <Card className="mt-6">
          <h2 className="font-semibold">Record goods receipt</h2>
          <p className="mb-3 text-sm text-slate-500">Enter what arrived today. You cannot receive more than was ordered. Damage must be reported within 48 hours.</p>
          <div className="space-y-2">
            {po.lines.filter((l: any) => l.backorder > 0).map((l: any) => (
              <div key={l.id} className="grid grid-cols-[1fr_110px_110px] items-center gap-2 text-sm">
                <span>{l.name} <span className="text-slate-500">(up to {l.backorder})</span></span>
                <input className="input" type="number" min={0} max={l.backorder} placeholder="Received" aria-label={`Received ${l.sku}`}
                  value={recv[l.id]?.got ?? ""} onChange={(e) => setRecv({ ...recv, [l.id]: { got: Number(e.target.value), bad: recv[l.id]?.bad ?? 0 } })} />
                <input className="input" type="number" min={0} placeholder="Damaged" aria-label={`Damaged ${l.sku}`}
                  value={recv[l.id]?.bad ?? ""} onChange={(e) => setRecv({ ...recv, [l.id]: { got: recv[l.id]?.got ?? 0, bad: Number(e.target.value) } })} />
              </div>
            ))}
          </div>
          <ErrorBox error={action.error} />
          <Button className="mt-4" onClick={record} loading={action.busy} disabled={Object.values(recv).every((v) => !v.got)}>Save goods receipt</Button>
        </Card>
      )}

      <h2 className="mb-2 mt-8 font-semibold">Goods receipts</h2>
      {po.receipts.length === 0 ? <p className="text-sm text-slate-500">Nothing received yet.</p> : (
        <div className="space-y-3">
          {po.receipts.map((g: any) => (
            <Card key={g.grn_no}>
              <p className="font-medium">{g.grn_no} <span className="text-sm font-normal text-slate-500">· received {fmtDateTime(g.received_at)}</span></p>
              <p className="text-sm text-slate-600">{g.lines.map((l: any) => `${l.sku}: ${l.qty_received} received, ${l.qty_damaged} damaged`).join(" · ")}</p>
              <Notice tone="info">Report damage by {fmtDateTime(g.report_damage_by)} (48 hours after delivery).</Notice>
            </Card>
          ))}
        </div>
      )}
    </>
  );
}
