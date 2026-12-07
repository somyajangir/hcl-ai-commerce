import { Link } from "react-router-dom";
import { api } from "../api";
import { useAuth } from "../auth";
import { inr } from "../format";
import { Badge, Card, ErrorBox, Loading, PageHeader, useLoad } from "../ui";

export default function Dashboard() {
  const { me } = useAuth();
  const reqs = useLoad(() => api.get("/requisitions"));
  const pos = useLoad(() => api.get("/purchase-orders").catch(() => []));
  if (!me) return null;

  const pending = (reqs.data ?? []).filter((r: any) => r.status === "SUBMITTED").length;
  const links: Record<string, [string, string][]> = {
    BUYER: [["/catalogue", "Browse catalogue and build a cart"], ["/assistant", "Ask the buying assistant"], ["/requisitions", "My requisitions"]],
    APPROVER: [["/approvals", "Approvals waiting for you"], ["/requisitions", "Requisitions"]],
    MANAGER: [["/approvals", "Approvals waiting for you"], ["/agents", "Agent console"]],
    FINANCE: [["/invoices", "Invoices and three-way match"], ["/purchase-orders", "Purchase orders"]],
    ADMIN: [["/invoices", "Invoices"], ["/documents", "Knowledge documents"], ["/agents", "Agent console"]],
  };

  return (
    <>
      <PageHeader title={`Welcome, ${me.name.split(" ")[0]}`} subtitle={`${me.organization.name} · GSTIN ${me.organization.gstin} · payment terms Net ${me.organization.payment_terms_days}`} />
      <div className="grid gap-4 md:grid-cols-3">
        <Card><p className="text-sm text-slate-500">Requisitions</p><p className="text-3xl font-semibold">{reqs.data?.length ?? "–"}</p><p className="text-xs text-slate-500">{pending} waiting for approval</p></Card>
        <Card><p className="text-sm text-slate-500">Purchase orders</p><p className="text-3xl font-semibold">{pos.data?.length ?? "–"}</p></Card>
        <Card><p className="text-sm text-slate-500">Company status</p><div className="mt-2"><Badge value={me.organization.status} /></div></Card>
      </div>

      <h2 className="mb-3 mt-8 text-lg font-semibold">Cost centers and budget</h2>
      <div className="grid gap-4 md:grid-cols-2">
        {me.cost_centers.map((c) => {
          const used = (Number(c.spent) / Number(c.annual_budget)) * 100;
          return (
            <Card key={c.id}>
              <div className="flex justify-between"><span className="font-medium">{c.code}</span><span className="text-sm text-slate-500">{c.name}</span></div>
              <div className="my-3 h-2 overflow-hidden rounded bg-slate-100"><div className={`h-full ${used > 85 ? "bg-red-500" : "bg-indigo-500"}`} style={{ width: `${Math.min(used, 100)}%` }} /></div>
              <div className="flex justify-between text-sm"><span>Spent {inr(c.spent)}</span><span className="font-medium">Remaining {inr(c.remaining)}</span></div>
              <p className="text-xs text-slate-500">Annual budget {inr(c.annual_budget)} (committed purchase orders count as spent)</p>
            </Card>
          );
        })}
      </div>
      <ErrorBox error={reqs.error} />
      {reqs.loading && <Loading />}

      <h2 className="mb-3 mt-8 text-lg font-semibold">Where to next</h2>
      <div className="grid gap-3 md:grid-cols-3">
        {(links[me.role] ?? []).map(([to, text]) => (
          <Link key={to} to={to} className="rounded-lg border border-slate-200 bg-white p-4 text-sm font-medium text-indigo-700 shadow-sm hover:bg-indigo-50">{text} →</Link>
        ))}
      </div>
    </>
  );
}
