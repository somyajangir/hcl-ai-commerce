import { FormEvent, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { Button, ErrorBox, Field, Notice, useAction } from "../ui";

// 3 simple steps: company -> tax ids -> administrator. The same rules are checked again on the server.
const empty = {
  legal_name: "", company_type: "Private Limited", state: "", address: "", requested_payment_terms_days: "30",
  gstin: "", pan: "", admin_name: "", admin_email: "", admin_mobile: "", password: "",
};
type Form = typeof empty;

const GSTIN = /^\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]$/;
const PAN = /^[A-Z]{5}\d{4}[A-Z]$/;

// Inline checks for one step. Returns messages per field; an empty object means the step is fine.
function check(step: number, f: Form): Partial<Record<keyof Form, string>> {
  const e: Partial<Record<keyof Form, string>> = {};
  if (step === 1 && f.legal_name.trim().length < 2) e.legal_name = "Enter the legal name of the company.";
  if (step === 2) {
    const g = f.gstin.toUpperCase(), p = f.pan.toUpperCase();
    if (g.length !== 15) e.gstin = `GSTIN must be exactly 15 characters (you typed ${g.length}).`;
    else if (!GSTIN.test(g)) e.gstin = "GSTIN format is not valid, e.g. 36ABCDE1234F1Z5.";
    if (!PAN.test(p)) e.pan = "PAN must be 10 characters, e.g. ABCDE1234F.";
    else if (g.length === 15 && g.slice(2, 12) !== p) e.pan = "PAN does not match characters 3 to 12 of the GSTIN.";
  }
  if (step === 3) {
    if (f.admin_name.trim().length < 2) e.admin_name = "Enter the administrator's name.";
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(f.admin_email)) e.admin_email = "Enter a valid work email.";
    if (!/^(\+91[- ]?)?[6-9]\d{9}$/.test(f.admin_mobile)) e.admin_mobile = "Enter a 10-digit Indian mobile number.";
    if (f.password.length < 8 || !/[A-Za-z]/.test(f.password) || !/\d/.test(f.password)) e.password = "At least 8 characters with a letter and a digit.";
  }
  return e;
}

export default function Register() {
  const [step, setStep] = useState(1);
  const [f, setF] = useState(empty);
  const [problems, setProblems] = useState<Partial<Record<keyof Form, string>>>({});
  const [done, setDone] = useState<{ status: string; message: string } | null>(null);
  const { busy, error, run } = useAction();
  const set = (k: keyof Form) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setF({ ...f, [k]: e.target.value });

  const submit = (e: FormEvent) => {
    e.preventDefault();
    const found = check(step, f);
    setProblems(found);
    if (Object.keys(found).length) return;              // inline errors shown, nothing is sent (AS-2)
    if (step < 3) { setStep(step + 1); return; }
    run(async () => setDone(await api.post("/organizations/register", {
      ...f, gstin: f.gstin.toUpperCase(), pan: f.pan.toUpperCase(), requested_payment_terms_days: Number(f.requested_payment_terms_days),
    })));
  };

  if (done) return (
    <div className="flex min-h-screen items-center justify-center p-4">
      <div className="max-w-md rounded-xl border bg-white p-8 shadow-sm">
        <h1 className="text-xl font-semibold">Registration received</h1>
        <Notice tone={done.status === "ACTIVE" ? "success" : "warn"}>{done.message}</Notice>
        <p className="text-xs text-slate-500">Verification is SIMULATED in this demo (no real government lookup).</p>
        <Link to="/login" className="mt-4 inline-block text-indigo-700 underline">Go to sign in</Link>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-100 p-4">
      <form onSubmit={submit} noValidate className="w-full max-w-lg rounded-xl border border-slate-200 bg-white p-8 shadow-sm">
        <h1 className="text-xl font-semibold">Register your company</h1>
        <ol className="my-4 flex gap-2 text-xs">
          {["Company", "Tax details", "Administrator"].map((s, i) => (
            <li key={s} className={`flex-1 rounded px-2 py-1 text-center ${step === i + 1 ? "bg-indigo-600 text-white" : "bg-slate-100 text-slate-500"}`}>{i + 1}. {s}</li>
          ))}
        </ol>
        <div className="space-y-4">
          {step === 1 && (<>
            <Field label="Legal name" error={problems.legal_name}><input className="input" value={f.legal_name} onChange={set("legal_name")} /></Field>
            <Field label="Company type"><select className="input" value={f.company_type} onChange={set("company_type")}><option>Private Limited</option><option>Public Limited</option><option>LLP</option><option>Partnership</option></select></Field>
            <Field label="State"><input className="input" value={f.state} onChange={set("state")} /></Field>
            <Field label="Registered address"><input className="input" value={f.address} onChange={set("address")} /></Field>
            <Field label="Requested payment terms"><select className="input" value={f.requested_payment_terms_days} onChange={set("requested_payment_terms_days")}><option value="30">Net 30</option><option value="45">Net 45</option><option value="60">Net 60</option></select></Field>
          </>)}
          {step === 2 && (<>
            <Field label="GSTIN" error={problems.gstin} hint="15 characters, e.g. 36ABCDE1234F1Z5"><input className="input uppercase" maxLength={20} value={f.gstin} onChange={set("gstin")} /></Field>
            <Field label="PAN" error={problems.pan} hint="Must match characters 3-12 of the GSTIN"><input className="input uppercase" maxLength={12} value={f.pan} onChange={set("pan")} /></Field>
          </>)}
          {step === 3 && (<>
            <Field label="Administrator name" error={problems.admin_name}><input className="input" value={f.admin_name} onChange={set("admin_name")} /></Field>
            <Field label="Work email" error={problems.admin_email}><input className="input" type="email" value={f.admin_email} onChange={set("admin_email")} /></Field>
            <Field label="Mobile" error={problems.admin_mobile}><input className="input" inputMode="tel" value={f.admin_mobile} onChange={set("admin_mobile")} /></Field>
            <Field label="Password" error={problems.password} hint="At least 8 characters with a letter and a digit"><input className="input" type="password" value={f.password} onChange={set("password")} /></Field>
          </>)}
          {Object.keys(problems).length > 0 && <p role="alert" className="text-sm text-red-700">Please fix the highlighted fields.</p>}
        </div>
        <ErrorBox error={error} />
        <div className="mt-6 flex justify-between">
          {step > 1 ? <Button type="button" variant="secondary" onClick={() => { setProblems({}); setStep(step - 1); }}>Back</Button> : <Link to="/login" className="self-center text-sm text-slate-500 underline">Cancel</Link>}
          <Button type="submit" loading={busy}>{step < 3 ? "Next" : "Register"}</Button>
        </div>
      </form>
    </div>
  );
}
