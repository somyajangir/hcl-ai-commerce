import { useState } from "react";
import { api } from "../api";
import { label } from "../format";
import { inr } from "../format";
import { Badge, Button, Card, ErrorBox, Field, Loading, Notice, PageHeader, Table, useAction, useLoad } from "../ui";

const ROLES = ["BUYER", "APPROVER", "FINANCE", "MANAGER", "ADMIN"];
const LEVELS = ["DEPT_HEAD", "FINANCE_CONTROLLER", "CFO"];
type Tab = "users" | "cost" | "matrix";

export default function Admin() {
  const [tab, setTab] = useState<Tab>("users");
  const tabs: [Tab, string][] = [["users", "Users"], ["cost", "Cost centers and budgets"], ["matrix", "Approval matrix"]];
  return (
    <>
      <PageHeader title="Administration" subtitle="Manage the people and budgets of your company. Everything here is limited to your own company."
        actions={tabs.map(([k, t]) => <Button key={k} variant={tab === k ? "primary" : "secondary"} onClick={() => setTab(k)}>{t}</Button>)} />
      {tab === "users" && <Users />}
      {tab === "cost" && <CostCenters />}
      {tab === "matrix" && <Matrix />}
    </>
  );
}

function Users() {
  const users = useLoad(() => api.get("/admin/users"));
  const ccs = useLoad(() => api.get("/admin/cost-centers"));
  const action = useAction();
  const empty = { name: "", email: "", mobile: "", role: "BUYER", approver_level: "DEPT_HEAD", cost_center_id: "", password: "" };
  const [f, setF] = useState(empty);
  const [ok, setOk] = useState("");
  const set = (k: keyof typeof empty) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setF({ ...f, [k]: e.target.value });

  const invite = () => action.run(async () => {
    await api.post("/admin/users", { ...f, approver_level: f.role === "APPROVER" ? f.approver_level : null, cost_center_id: f.cost_center_id ? Number(f.cost_center_id) : null });
    setOk(`Invited ${f.email}. Share the temporary password with them; they sign in at the normal login page.`);
    setF(empty);
    users.reload();
  });
  const change = (id: number, body: object) => action.run(async () => { await api.put(`/admin/users/${id}`, body); users.reload(); });

  return (
    <>
      <ErrorBox error={action.error ?? users.error} />
      {ok && <Notice tone="success">{ok}</Notice>}
      {users.loading && <Loading />}
      {users.data && (
        <Table head={["Name", "Email", "Role", "Approval level", "Cost center", "Status", ""]}>
          {users.data.map((u: any) => (
            <tr key={u.id}>
              <td className="px-4 py-2.5 font-medium">{u.name}</td><td className="px-4 py-2.5 text-xs">{u.email}</td>
              <td className="px-4 py-2.5">
                <select className="input py-1" value={u.role} onChange={(e) => change(u.id, { role: e.target.value, approver_level: e.target.value === "APPROVER" ? (u.approver_level ?? "DEPT_HEAD") : null })} aria-label={`Role of ${u.name}`}>
                  {ROLES.map((r) => <option key={r}>{r}</option>)}</select>
              </td>
              <td className="px-4 py-2.5">{u.approver_level ? label(u.approver_level) : "—"}</td>
              <td className="px-4 py-2.5">{u.cost_center ?? "—"}</td>
              <td className="px-4 py-2.5"><Badge value={u.status === "ACTIVE" ? "ACTIVE" : "REJECTED"} text={u.status === "ACTIVE" ? "Active" : "Inactive"} /></td>
              <td className="px-4 py-2.5 text-right"><Button variant="ghost" onClick={() => change(u.id, { status: u.status === "ACTIVE" ? "INACTIVE" : "ACTIVE" })} disabled={action.busy}>{u.status === "ACTIVE" ? "Deactivate" : "Activate"}</Button></td>
            </tr>
          ))}
        </Table>
      )}
      <Card className="mt-6">
        <h2 className="mb-3 font-semibold">Invite a user</h2>
        <div className="grid gap-3 md:grid-cols-3">
          <Field label="Name"><input className="input" value={f.name} onChange={set("name")} /></Field>
          <Field label="Work email"><input className="input" type="email" value={f.email} onChange={set("email")} /></Field>
          <Field label="Mobile (optional)"><input className="input" value={f.mobile} onChange={set("mobile")} /></Field>
          <Field label="Role"><select className="input" value={f.role} onChange={set("role")}>{ROLES.map((r) => <option key={r}>{r}</option>)}</select></Field>
          {f.role === "APPROVER" && <Field label="Approval level"><select className="input" value={f.approver_level} onChange={set("approver_level")}>{LEVELS.map((l) => <option key={l} value={l}>{label(l)}</option>)}</select></Field>}
          <Field label="Cost center (buyers)"><select className="input" value={f.cost_center_id} onChange={set("cost_center_id")}><option value="">None</option>{(ccs.data ?? []).map((c: any) => <option key={c.id} value={c.id}>{c.code}</option>)}</select></Field>
          <Field label="Temporary password" hint="At least 8 characters with a letter and a digit"><input className="input" type="password" value={f.password} onChange={set("password")} /></Field>
        </div>
        <Button className="mt-3" onClick={invite} loading={action.busy}>Invite user</Button>
      </Card>
    </>
  );
}

function CostCenters() {
  const ccs = useLoad(() => api.get("/admin/cost-centers"));
  const action = useAction();
  const [edit, setEdit] = useState<Record<number, string>>({});
  const save = (id: number) => action.run(async () => { await api.put(`/admin/cost-centers/${id}`, { annual_budget: edit[id] }); setEdit({ ...edit, [id]: "" }); ccs.reload(); });
  return (
    <>
      <ErrorBox error={action.error ?? ccs.error} />
      {ccs.loading && <Loading />}
      {ccs.data && (
        <Table head={["Cost center", "Department head", "Annual budget", "Spent or committed", "Remaining", "New budget"]}>
          {ccs.data.map((c: any) => (
            <tr key={c.id}>
              <td className="px-4 py-2.5 font-medium">{c.code}<span className="block text-xs font-normal text-slate-500">{c.name}</span></td>
              <td className="px-4 py-2.5">{c.dept_head ?? "—"}</td><td className="px-4 py-2.5">{inr(c.annual_budget)}</td>
              <td className="px-4 py-2.5">{inr(c.spent)}</td><td className="px-4 py-2.5">{inr(c.remaining)}</td>
              <td className="px-4 py-2.5"><span className="flex gap-2"><input className="input w-32 py-1" inputMode="decimal" placeholder="e.g. 6000000" value={edit[c.id] ?? ""} onChange={(e) => setEdit({ ...edit, [c.id]: e.target.value })} aria-label={`New budget for ${c.code}`} />
                <Button variant="secondary" onClick={() => save(c.id)} disabled={action.busy || !edit[c.id]}>Save</Button></span></td>
            </tr>
          ))}
        </Table>
      )}
      <p className="mt-3 text-xs text-slate-500">A budget cannot be set lower than the amount already spent or committed by issued purchase orders.</p>
    </>
  );
}

function Matrix() {
  const m = useLoad(() => api.get("/admin/approval-matrix"));
  return (
    <>
      <Notice tone="info">The approval matrix is stored as configuration (table <code>approval_rule</code>), not in the code. It is shared by every company, so it is read-only here and changed by ProcureHub staff. Values exclude GST.</Notice>
      {m.data && (
        <Table head={["Order value", "Approval route"]}>
          {m.data.map((r: any, i: number) => (
            <tr key={i}><td className="px-4 py-2.5">{r.up_to ? `Up to ${inr(r.up_to)}` : "Above the previous limit"} <span className="text-xs text-slate-500">(version {r.version})</span></td>
              <td className="px-4 py-2.5">{r.auto_approve ? "Auto-approved when every item is on contract" : r.levels.map(label).join(" → ")}</td></tr>
          ))}
          <tr><td className="px-4 py-2.5">Any off-contract item</td><td className="px-4 py-2.5">Procurement manager is added, whatever the value</td></tr>
        </Table>
      )}
    </>
  );
}
