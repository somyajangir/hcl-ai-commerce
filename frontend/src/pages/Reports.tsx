import { useState } from "react";
import { api } from "../api";
import { fmtDateTime, inr } from "../format";
import { Button, ErrorBox, Loading, PageHeader, Table, useLoad } from "../ui";

type Tab = "spend" | "suppliers" | "audit";

export default function Reports() {
  const [tab, setTab] = useState<Tab>("spend");
  const tabs: [Tab, string][] = [["spend", "Spend"], ["suppliers", "Supplier performance"], ["audit", "Audit log"]];
  return (
    <>
      <PageHeader title="Reports" subtitle="Numbers come straight from the database for your company; nothing here is estimated by AI."
        actions={tabs.map(([k, t]) => <Button key={k} variant={tab === k ? "primary" : "secondary"} onClick={() => setTab(k)}>{t}</Button>)} />
      {tab === "spend" && <Spend />}
      {tab === "suppliers" && <Suppliers />}
      {tab === "audit" && <Audit />}
    </>
  );
}

function Spend() {
  const r = useLoad(() => api.get("/reports/spend"));
  return (
    <>
      <ErrorBox error={r.error} />
      {r.loading && <Loading />}
      {r.data && (<>
        <div className="mb-3 flex justify-end"><Button variant="secondary" onClick={() => api.download("/reports/spend.csv", "spend-report.csv")}>Export CSV</Button></div>
        <h2 className="mb-2 font-semibold">By cost center</h2>
        <Table head={["Cost center", "Budget", "Spent or committed", "Remaining", "Used"]}>
          {r.data.by_cost_center.map((c: any) => (
            <tr key={c.id}><td className="px-4 py-2.5 font-medium">{c.code}</td><td className="px-4 py-2.5">{inr(c.annual_budget)}</td><td className="px-4 py-2.5">{inr(c.spent)}</td><td className="px-4 py-2.5">{inr(c.remaining)}</td>
              <td className="px-4 py-2.5"><span className="flex items-center gap-2"><span className="h-2 w-24 overflow-hidden rounded bg-slate-200"><span className={`block h-2 ${c.used_pct > 85 ? "bg-red-500" : "bg-indigo-500"}`} style={{ width: `${Math.min(c.used_pct, 100)}%` }} /></span>{c.used_pct}%</span></td></tr>
          ))}
        </Table>
        <h2 className="mb-2 mt-6 font-semibold">By category (purchase orders, excluding GST)</h2>
        <Table head={["Category", "Spend"]}>
          {r.data.by_category.map((c: any) => <tr key={c.category}><td className="px-4 py-2.5">{c.category}</td><td className="px-4 py-2.5">{inr(c.spend)}</td></tr>)}
        </Table>
      </>)}
    </>
  );
}

function Suppliers() {
  const r = useLoad(() => api.get("/reports/suppliers"));
  return (
    <>
      <ErrorBox error={r.error} />
      {r.loading && <Loading />}
      {r.data && (
        <Table head={["Supplier", "Order lines", "Fully delivered on time", "On-time rate"]}>
          {r.data.map((s: any) => <tr key={s.supplier}><td className="px-4 py-2.5 font-medium">{s.supplier}</td><td className="px-4 py-2.5">{s.lines}</td><td className="px-4 py-2.5">{s.on_time}</td><td className="px-4 py-2.5">{s.on_time_pct}%</td></tr>)}
        </Table>
      )}
    </>
  );
}

function Audit() {
  const r = useLoad(() => api.get("/reports/audit"));
  return (
    <>
      <ErrorBox error={r.error} />
      {r.loading && <Loading />}
      {r.data && (
        <Table head={["When", "Who", "Event", "Record", "Detail"]}>
          {r.data.map((a: any) => <tr key={a.id}><td className="px-4 py-2 text-xs">{fmtDateTime(a.at)}</td><td className="px-4 py-2">{a.actor}</td><td className="px-4 py-2 font-medium">{a.action}</td><td className="px-4 py-2 text-xs">{a.entity} {a.entity_id ?? ""}</td><td className="px-4 py-2 text-xs text-slate-600">{a.detail}</td></tr>)}
        </Table>
      )}
      <p className="mt-3 text-xs text-slate-500">The audit log is append-only: the application never edits or deletes these rows.</p>
    </>
  );
}
