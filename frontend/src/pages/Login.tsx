import { FormEvent, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useAuth } from "../auth";
import { Button, ErrorBox, Field, useAction } from "../ui";

// Demo accounts (all use the password Demo@1234). Clearly labelled sample data.
const DEMO = [
  ["Buyer (CC-PUN-IT)", "rohan.mehta@meridian-ind.example"], ["Buyer (CC-HYD-OPS)", "meera.pillai@meridian-ind.example"],
  ["Department head", "suresh.menon@meridian-ind.example"], ["Finance controller", "kavita.rao@meridian-ind.example"],
  ["Finance (accounts payable)", "neeraj.bhat@meridian-ind.example"], ["Procurement manager", "vikram.shah@meridian-ind.example"],
  ["CFO", "harish.menon@meridian-ind.example"], ["Admin", "isha.verma@meridian-ind.example"],
  ["Zenith buyer (second company)", "anand.kulkarni@zenith-tex.example"],
];

export default function Login() {
  const { login } = useAuth();
  const nav = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const { busy, error, run } = useAction();

  const submit = (e: FormEvent) => {
    e.preventDefault();
    run(async () => nav(await login(email, password)));
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-100 p-4">
      <div className="grid w-full max-w-4xl gap-6 md:grid-cols-2">
        <form onSubmit={submit} className="rounded-xl border border-slate-200 bg-white p-8 shadow-sm">
          <h1 className="text-2xl font-semibold">ProcureHub</h1>
          <p className="mb-6 mt-1 text-sm text-slate-500">B2B procurement portal. Sign in to continue.</p>
          <div className="space-y-4">
            <Field label="Work email"><input className="input" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} autoFocus /></Field>
            <Field label="Password"><input className="input" type="password" required value={password} onChange={(e) => setPassword(e.target.value)} /></Field>
          </div>
          <ErrorBox error={error} />
          <Button type="submit" loading={busy} className="mt-4 w-full">Sign in</Button>
          <p className="mt-4 text-center text-sm text-slate-500">New company? <Link className="text-indigo-700 underline" to="/register">Register</Link></p>
        </form>
        <div className="rounded-xl border border-slate-200 bg-white p-8 shadow-sm">
          <h2 className="font-semibold">Demo accounts</h2>
          <p className="mb-3 text-xs text-slate-500">Sample data for the hackathon. Password for all: <code className="rounded bg-slate-100 px-1">Demo@1234</code>. Click to fill.</p>
          <ul className="space-y-1.5">
            {DEMO.map(([role, mail]) => (
              <li key={mail}>
                <button type="button" className="flex w-full items-center justify-between rounded-md border border-slate-200 px-3 py-2 text-left text-sm hover:bg-indigo-50"
                  onClick={() => { setEmail(mail); setPassword("Demo@1234"); }}>
                  <span className="font-medium">{role}</span><span className="text-xs text-slate-500">{mail}</span>
                </button>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </div>
  );
}
