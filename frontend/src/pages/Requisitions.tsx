import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "../api";
import { useAuth } from "../auth";
import { fmtDate, fmtDateTime, inr, label } from "../format";
import { Badge, Button, Card, Empty, ErrorBox, Loading, Notice, PageHeader, Table, useAction, useLoad } from "../ui";

export default function Requisitions() {
  const { id } = useParams();
  return id ? <Detail id={id} /> : <List />;
}

function List() {
  const { me } = useAuth();
  const nav = useNavigate();
  const { data, error, loading } = useLoad(() => api.get("/requisitions"));
  return (
    <>
      <PageHeader title="Requisitions" subtitle="Internal purchase requests and where they stand."
        actions={me?.role === "BUYER" ? <Button onClick={() => nav("/catalogue")}>New from catalogue</Button> : undefined} />
      <ErrorBox error={error} />
      {loading && <Loading />}
      {data && data.length === 0 && <Empty title="No requisitions yet" hint="Add items to your cart in the catalogue, then create a requisition." />}
      {data && data.length > 0 && (
        <Table head={["Number", "Status", "Lines", "Subtotal (ex GST)", "Total", ""]}>
          {data.map((r: any) => (
            <tr key={r.id} className="hover:bg-slate-50">
              <td className="px-4 py-2.5 font-medium">{r.req_no}</td>
              <td className="px-4 py-2.5"><Badge value={r.status} /></td>
              <td className="px-4 py-2.5">{r.lines}</td>
              <td className="px-4 py-2.5">{inr(r.subtotal)}</td>
              <td className="px-4 py-2.5">{inr(r.total)}</td>
              <td className="px-4 py-2.5 text-right"><Link className="text-indigo-700 underline" to={`/requisitions/${r.id}`}>Open</Link></td>
            </tr>
          ))}
        </Table>
      )}
    </>
  );
}

function Detail({ id }: { id: string }) {
  const { me, refresh } = useAuth();
  const { data: req, error, loading, reload } = useLoad(() => api.get(`/requisitions/${id}`), [id]);
  const action = useAction();
  const [qtys, setQtys] = useState<Record<string, number>>({});
  useEffect(() => { if (req) setQtys(Object.fromEntries(req.lines.map((l: any) => [l.sku, l.quantity]))); }, [req]);

  if (loading && !req) return <Loading />;
  if (error && !req) return <ErrorBox error={error} />;
  if (!req) return null;
  const mine = me?.role === "BUYER" && req.requester_id === me.id;
  const editable = mine && (req.status === "DRAFT" || req.status === "CHANGES_REQUESTED");
  const p = req.preview;

  const saveEdits = () => action.run(async () => {
    await api.put(`/requisitions/${id}`, { items: Object.entries(qtys).filter(([, q]) => q > 0).map(([sku, quantity]) => ({ sku, quantity })) });
    reload();
  });
  const submit = () => action.run(async () => { await api.post(`/requisitions/${id}/submit`); await refresh(); reload(); });

  return (
    <>
      <PageHeader title={req.req_no} subtitle={`Raised by ${req.requester} · ${p.cost_center} · deliver to ${req.delivery_location || "—"}${req.required_by ? ` by ${req.required_by}` : ""}`}
        actions={<Badge value={req.status} />} />
      {req.status_note && <Notice tone={req.status === "REJECTED" ? "warn" : "info"}>{req.status_note}</Notice>}
      <ErrorBox error={action.error} />

      <div className="grid gap-6 lg:grid-cols-[1fr_320px]">
        <div className="space-y-6">
          <Table head={["Item", "Quantity", "Unit price", "Line total", "Contract"]}>
            {req.lines.map((l: any) => (
              <tr key={l.sku}>
                <td className="px-4 py-2.5"><p className="font-medium">{l.name}</p><p className="text-xs text-slate-500">{l.sku}</p></td>
                <td className="px-4 py-2.5">{editable ? <input className="input w-24" type="number" min={0} value={qtys[l.sku] ?? l.quantity} onChange={(e) => setQtys({ ...qtys, [l.sku]: Number(e.target.value) })} /> : l.quantity}</td>
                <td className="px-4 py-2.5">{inr(l.unit_price)}</td>
                <td className="px-4 py-2.5">{inr(l.line_total)}</td>
                <td className="px-4 py-2.5">{l.on_contract ? <Badge value="ACTIVE" text="On contract" /> : <Badge value="ABOVE_LIMIT" text="Off-contract" />}</td>
              </tr>
            ))}
          </Table>
          {req.justification && <Card><p className="text-sm font-medium">Justification</p><p className="text-sm text-slate-600">{req.justification}</p></Card>}

          <Card>
            <h2 className="mb-3 font-semibold">Approval route</h2>
            {req.steps.length === 0 && <p className="text-sm text-slate-500">{p.auto_approve ? "This order is small and on contract, so it is approved automatically on submit." : "No approval steps yet. They are created when you submit."}</p>}
            <ol className="space-y-3">
              {req.steps.map((s: any) => (
                <li key={s.step_no} className="flex items-start gap-3 text-sm">
                  <span className="mt-0.5 flex h-6 w-6 items-center justify-center rounded-full bg-slate-100 text-xs font-medium">{s.step_no}</span>
                  <div className="flex-1">
                    <p><span className="font-medium">{s.label}</span> · {s.approver} {s.decision ? <Badge value={s.decision} /> : <Badge value="SUBMITTED" text="Waiting" />}</p>
                    {s.comment && <p className="text-slate-600">“{s.comment}”</p>}
                    {s.decided_at && <p className="text-xs text-slate-500">{fmtDateTime(s.decided_at)}</p>}
                  </div>
                </li>
              ))}
            </ol>
          </Card>

          {req.purchase_orders.length > 0 && (
            <Card><h2 className="mb-2 font-semibold">Purchase orders created</h2>
              {req.purchase_orders.map((po: any) => <p key={po.id}><Link className="text-indigo-700 underline" to={`/purchase-orders/${po.id}`}>{po.po_no}</Link></p>)}
            </Card>
          )}
        </div>

        <aside className="space-y-4">
          <Card>
            <dl className="space-y-1 text-sm">
              <div className="flex justify-between"><dt>Subtotal</dt><dd>{inr(req.subtotal)}</dd></div>
              <div className="flex justify-between"><dt>GST</dt><dd>{inr(req.gst)}</dd></div>
              <div className="flex justify-between font-semibold"><dt>Total</dt><dd>{inr(req.total)}</dd></div>
            </dl>
          </Card>
          <Card>
            <h3 className="mb-2 text-sm font-semibold">Budget check ({p.cost_center})</h3>
            <dl className="space-y-1 text-sm">
              <div className="flex justify-between"><dt>Remaining now</dt><dd>{inr(p.budget_before)}</dd></div>
              <div className="flex justify-between"><dt>After this order</dt><dd className={p.budget_ok ? "" : "text-red-700"}>{inr(p.budget_after)}</dd></div>
            </dl>
            {p.budget_ok ? <p className="mt-2 text-xs text-emerald-700">Within budget (GST not counted)</p> : <Notice tone="warn">Not enough budget. Reduce quantities or use another cost center.</Notice>}
            {["DRAFT", "CHANGES_REQUESTED"].includes(req.status) && (
              <p className="mt-2 text-xs text-slate-600">Approval route: {p.auto_approve ? "automatic" : p.route.join(" → ") || "none"}</p>
            )}
          </Card>
          {p.warnings.map((w: string) => <Notice key={w} tone="warn">{w}</Notice>)}
          {p.split_delivery?.length > 0 && (
            <Notice tone="info"><b>Split delivery</b>
              {p.split_delivery.map((d: any) => <p key={d.sku} className="mt-1">{d.sku}: {d.ship_now} ship now ({fmtDate(d.ship_now_date)}), the other {d.ship_later} follow on {fmtDate(d.ship_later_date)}{req.required_by && d.ship_later_date <= req.required_by ? " (before the required-by date)" : req.required_by ? " (AFTER the required-by date)" : ""}.</p>)}
            </Notice>
          )}
          {editable && (
            <div className="space-y-2">
              <Button variant="secondary" className="w-full" onClick={saveEdits} loading={action.busy}>Save quantities</Button>
              <Button className="w-full" onClick={submit} loading={action.busy} disabled={!p.budget_ok}>{label("submit")} for approval</Button>
            </div>
          )}
        </aside>
      </div>
    </>
  );
}
