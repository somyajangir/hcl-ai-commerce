import { FormEvent, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api";
import { useAuth } from "../auth";
import { inr } from "../format";
import { Badge, Button, Card, Empty, ErrorBox, Field, Loading, Modal, Notice, PageHeader, useAction, useLoad } from "../ui";

export default function Catalogue() {
  const { me } = useAuth();
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState("");
  const [search, setSearch] = useState("");   // the text actually sent (updates when the user presses Search)
  const [qty, setQty] = useState<Record<string, number>>({});
  const [showReq, setShowReq] = useState(false);
  const [page, setPage] = useState(1);

  const items = useLoad(() => api.get(`/catalog/items?query=${encodeURIComponent(search)}&category=${encodeURIComponent(category)}&page=${page}`), [search, category, page]);
  const pages = Math.max(1, Math.ceil((items.data?.total ?? 0) / (items.data?.page_size ?? 24)));
  const cart = useLoad(() => api.get("/cart"));
  const action = useAction();

  const lines: { sku: string; quantity: number }[] = (cart.data?.lines ?? []).map((l: any) => ({ sku: l.sku, quantity: l.quantity }));

  // The cart is always sent as a whole list of {sku, quantity}; the server prices it.
  const saveCart = (next: { sku: string; quantity: number }[]) =>
    action.run(async () => { await api.put("/cart", { items: next }); cart.reload(); });
  const add = (sku: string) => {
    const q = qty[sku] || 1;
    const existing = lines.find((l) => l.sku === sku);
    saveCart(existing ? lines.map((l) => (l.sku === sku ? { sku, quantity: l.quantity + q } : l)) : [...lines, { sku, quantity: q }]);
  };
  const remove = (sku: string) => saveCart(lines.filter((l) => l.sku !== sku));

  return (
    <>
      <PageHeader title="Catalogue" subtitle="Prices shown are your company's contract prices. Larger quantities unlock lower tiers." />
      {items.data && !items.data.prices_visible && <Notice tone="warn">Prices are hidden until your company is verified.</Notice>}
      <div className="grid gap-6 lg:grid-cols-[1fr_340px]">
        <div>
          <form className="mb-4 flex flex-wrap gap-2" onSubmit={(e: FormEvent) => { e.preventDefault(); setPage(1); setSearch(query); }}>
            <input className="input max-w-xs" placeholder="Search by name or SKU" value={query} onChange={(e) => setQuery(e.target.value)} />
            <select className="input max-w-[200px]" value={category} onChange={(e) => { setPage(1); setCategory(e.target.value); }}>
              <option value="">All categories</option>
              {(items.data?.categories ?? []).map((c: string) => <option key={c}>{c}</option>)}
            </select>
            <Button type="submit" variant="secondary">Search</Button>
          </form>
          <ErrorBox error={items.error} />
          {items.loading && <Loading />}
          {!items.loading && items.data?.items.length === 0 && <Empty title="No items found" hint="Try a different search or category." />}
          <div className="grid gap-4 md:grid-cols-2">
            {(items.data?.items ?? []).map((it: any) => (
              <Card key={it.sku}>
                <div className="flex items-start justify-between gap-2">
                  <div><p className="font-medium">{it.name}</p><p className="text-xs text-slate-500">{it.sku} · {it.category} · {it.supplier}</p></div>
                  <Badge value={it.stock_status} />
                </div>
                <p className="mt-2 text-xs text-slate-600">{Object.entries(it.specifications).map(([k, v]) => `${k}: ${v}`).join(" · ")}</p>
                {it.on_contract ? (
                  <table className="mt-3 w-full text-sm">
                    <tbody>
                      {it.tiers.map((t: any, i: number) => {
                        const next = it.tiers[i + 1]?.min_qty;
                        const q = qty[it.sku] || 1;
                        const active = q >= t.min_qty && (!next || q < next);
                        return <tr key={t.min_qty} className={active ? "bg-indigo-50 font-medium" : ""}><td className="px-2 py-0.5">{t.min_qty}{next ? `–${next - 1}` : "+"} units</td><td className="px-2 py-0.5 text-right">{inr(t.unit_price)}</td></tr>;
                      })}
                    </tbody>
                  </table>
                ) : (
                  <p className="mt-3 text-sm text-amber-800">{items.data.prices_visible ? <>Not on your contract. List price {inr(it.list_price)}. <Badge value="ABOVE_LIMIT" text="Off-contract: extra approval" /></> : "Price hidden"}</p>
                )}
                {it.on_contract && <p className="mt-2 text-xs text-slate-500">List price {inr(it.list_price)} per unit (your contract price is lower).</p>}
                <p className="mt-1 text-xs text-slate-500">Lead time {it.lead_time_days} days · {it.stock} in stock</p>
                {it.stock_status === "LOW_STOCK" && <p className="mt-1 text-xs text-amber-800">Low stock: part ships now, the rest in about {it.lead_time_days} days.</p>}
                <button className="mt-1 text-xs text-indigo-700 underline" onClick={() => api.download(`/catalog/items/${it.sku}/datasheet`, `${it.sku}-datasheet.md`)}>Download datasheet</button>
                <div className="mt-3 flex gap-2">
                  <input className="input w-24" type="number" min={1} value={qty[it.sku] ?? 1} onChange={(e) => setQty({ ...qty, [it.sku]: Math.max(1, Number(e.target.value)) })} aria-label={`Quantity for ${it.name}`} />
                  <Button onClick={() => add(it.sku)} disabled={!items.data.prices_visible} className="flex-1">Add to cart</Button>
                </div>
              </Card>
            ))}
          </div>
          {items.data && items.data.total > items.data.page_size && (
            <div className="mt-4 flex items-center justify-between text-sm text-slate-600">
              <span>{items.data.total} items · page {page} of {pages}</span>
              <span className="flex gap-2"><Button variant="secondary" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</Button><Button variant="secondary" disabled={page >= pages} onClick={() => setPage(page + 1)}>Next</Button></span>
            </div>
          )}
        </div>

        <aside>
          <Card className="sticky top-4">
            <h2 className="font-semibold">Your cart</h2>
            <ErrorBox error={action.error} />
            {cart.loading && !cart.data && <Loading />}
            {cart.data && lines.length === 0 && <p className="py-4 text-sm text-slate-500">Your cart is empty. Add items from the catalogue.</p>}
            {cart.data?.lines.map((l: any) => (
              <div key={l.sku} className="border-b border-slate-100 py-2 text-sm">
                <div className="flex justify-between gap-2"><span className="font-medium">{l.name}</span><button className="text-xs text-red-600" onClick={() => remove(l.sku)}>Remove</button></div>
                <div className="flex justify-between text-slate-600"><span>{l.quantity} × {inr(l.unit_price)}</span><span>{inr(l.line_total)}</span></div>
                {!l.on_contract && <p className="text-xs text-amber-700">Off-contract item</p>}
              </div>
            ))}
            {cart.data && lines.length > 0 && (
              <>
                <dl className="mt-3 space-y-1 text-sm">
                  <div className="flex justify-between"><dt>Subtotal</dt><dd>{inr(cart.data.subtotal)}</dd></div>
                  <div className="flex justify-between"><dt>GST 18%</dt><dd>{inr(cart.data.gst)}</dd></div>
                  <div className="flex justify-between font-semibold"><dt>Total</dt><dd>{inr(cart.data.total)}</dd></div>
                </dl>
                <Button className="mt-4 w-full" onClick={() => setShowReq(true)}>Create requisition</Button>
              </>
            )}
          </Card>
        </aside>
      </div>
      {showReq && me && <RequisitionModal costCenters={me.cost_centers} onClose={() => setShowReq(false)} />}
    </>
  );
}

function RequisitionModal({ costCenters, onClose }: { costCenters: any[]; onClose: () => void }) {
  const nav = useNavigate();
  const [f, setF] = useState({ cost_center_id: costCenters[0]?.id ?? 0, delivery_location: "", required_by: "", justification: "" });
  const { busy, error, run } = useAction();
  useEffect(() => setF((x) => x), []);
  const submit = (e: FormEvent) => {
    e.preventDefault();
    run(async () => {
      const req = await api.post("/requisitions", { ...f, cost_center_id: Number(f.cost_center_id), required_by: f.required_by || null });
      nav(`/requisitions/${req.id}`);
    });
  };
  return (
    <Modal title="Create requisition" onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        <Field label="Cost center">
          <select className="input" value={f.cost_center_id} onChange={(e) => setF({ ...f, cost_center_id: Number(e.target.value) })}>
            {costCenters.map((c) => <option key={c.id} value={c.id}>{c.code} (remaining {inr(c.remaining)})</option>)}
          </select>
        </Field>
        <Field label="Delivery location"><input className="input" required minLength={2} value={f.delivery_location} onChange={(e) => setF({ ...f, delivery_location: e.target.value })} /></Field>
        <Field label="Required by"><input className="input" type="date" value={f.required_by} onChange={(e) => setF({ ...f, required_by: e.target.value })} /></Field>
        <Field label="Justification"><textarea className="input" rows={3} value={f.justification} onChange={(e) => setF({ ...f, justification: e.target.value })} /></Field>
        <ErrorBox error={error} />
        <div className="flex justify-end gap-2"><Button type="button" variant="secondary" onClick={onClose}>Cancel</Button><Button type="submit" loading={busy}>Create draft</Button></div>
      </form>
    </Modal>
  );
}
