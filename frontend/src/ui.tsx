// Small reusable building blocks, so every page looks the same.
import { ReactNode, useEffect, useState } from "react";
import { ApiError } from "./api";
import { label } from "./format";

export function PageHeader({ title, subtitle, actions }: { title: string; subtitle?: string; actions?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-start justify-between gap-3">
      <div>
        <h1 className="text-2xl font-semibold text-slate-900">{title}</h1>
        {subtitle && <p className="mt-1 text-sm text-slate-500">{subtitle}</p>}
      </div>
      <div className="flex gap-2">{actions}</div>
    </div>
  );
}

export function Card({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <div className={`rounded-lg border border-slate-200 bg-white p-5 shadow-sm ${className}`}>{children}</div>;
}

type Variant = "primary" | "secondary" | "danger" | "ghost";
const VARIANTS: Record<Variant, string> = {
  primary: "bg-indigo-600 text-white hover:bg-indigo-700 disabled:bg-indigo-300",
  secondary: "border border-slate-300 bg-white text-slate-700 hover:bg-slate-50 disabled:text-slate-400",
  danger: "bg-red-600 text-white hover:bg-red-700 disabled:bg-red-300",
  ghost: "text-indigo-700 hover:bg-indigo-50",
};
export function Button({ variant = "primary", loading, className = "", children, ...rest }:
  { variant?: Variant; loading?: boolean } & React.ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button {...rest} disabled={rest.disabled || loading}
      className={`inline-flex items-center justify-center gap-2 rounded-md px-3.5 py-2 text-sm font-medium transition disabled:cursor-not-allowed ${VARIANTS[variant]} ${className}`}>
      {loading && <Spinner small />}
      {children}
    </button>
  );
}

export function Spinner({ small }: { small?: boolean }) {
  const s = small ? "h-4 w-4" : "h-6 w-6";
  return <span className={`inline-block ${s} animate-spin rounded-full border-2 border-current border-t-transparent`} aria-label="Loading" />;
}

export function Loading({ text = "Loading…" }: { text?: string }) {
  return <div className="flex items-center gap-3 py-10 text-slate-500"><Spinner /> {text}</div>;
}

export function ErrorBox({ error }: { error: unknown }) {
  if (!error) return null;
  const msg = error instanceof ApiError || error instanceof Error ? error.message : "Something went wrong.";
  return <div role="alert" className="my-3 rounded-md border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">{msg}</div>;
}

export function Notice({ tone = "info", children }: { tone?: "info" | "warn" | "success"; children: ReactNode }) {
  const t = { info: "border-sky-200 bg-sky-50 text-sky-900", warn: "border-amber-200 bg-amber-50 text-amber-900", success: "border-emerald-200 bg-emerald-50 text-emerald-900" }[tone];
  return <div className={`my-3 rounded-md border px-4 py-3 text-sm ${t}`}>{children}</div>;
}

export function Empty({ title, hint }: { title: string; hint?: string }) {
  return (
    <div className="rounded-lg border border-dashed border-slate-300 bg-white px-6 py-12 text-center">
      <p className="font-medium text-slate-700">{title}</p>
      {hint && <p className="mt-1 text-sm text-slate-500">{hint}</p>}
    </div>
  );
}

const TONES: Record<string, string> = {
  ACTIVE: "bg-emerald-100 text-emerald-800", APPROVED: "bg-emerald-100 text-emerald-800", MATCHED: "bg-emerald-100 text-emerald-800",
  PAID: "bg-emerald-100 text-emerald-800", RECEIVED: "bg-emerald-100 text-emerald-800", EXECUTED: "bg-emerald-100 text-emerald-800",
  HIGH: "bg-emerald-100 text-emerald-800", IN_STOCK: "bg-emerald-100 text-emerald-800",
  SUBMITTED: "bg-sky-100 text-sky-800", ISSUED: "bg-sky-100 text-sky-800", ORDERED: "bg-sky-100 text-sky-800", PROPOSED: "bg-sky-100 text-sky-800",
  MEDIUM: "bg-amber-100 text-amber-800", PARTLY_RECEIVED: "bg-amber-100 text-amber-800", MATCHED_PARTIAL: "bg-amber-100 text-amber-800",
  CHANGES_REQUESTED: "bg-amber-100 text-amber-800", LOW_STOCK: "bg-amber-100 text-amber-800", PENDING_VERIFICATION: "bg-amber-100 text-amber-800",
  ABOVE_LIMIT: "bg-red-100 text-red-800", ON_HOLD: "bg-red-100 text-red-800", REJECTED: "bg-red-100 text-red-800", BLOCKED: "bg-red-100 text-red-800",
  LOW: "bg-red-100 text-red-800", OUT_OF_STOCK: "bg-red-100 text-red-800", DRAFT: "bg-slate-100 text-slate-700",
};
export function Badge({ value, text }: { value: string; text?: string }) {
  return <span className={`inline-block whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-medium ${TONES[value] ?? "bg-slate-100 text-slate-700"}`}>{text ?? label(value)}</span>;
}

export function Field({ label: l, children, hint, error }: { label: string; children: ReactNode; hint?: string; error?: string }) {
  return (
    <label className="block">
      <span className="mb-1 block text-sm font-medium text-slate-700">{l}</span>
      {children}
      {error ? <span role="alert" className="mt-1 block text-xs font-medium text-red-700">{error}</span>
        : hint && <span className="mt-1 block text-xs text-slate-500">{hint}</span>}
    </label>
  );
}

export function Table({ head, children }: { head: string[]; children: ReactNode }) {
  return (
    <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white shadow-sm">
      <table className="min-w-full divide-y divide-slate-200 text-sm">
        <thead className="bg-slate-50">
          <tr>{head.map((h) => <th key={h} className="px-4 py-2.5 text-left text-xs font-semibold uppercase tracking-wide text-slate-500">{h}</th>)}</tr>
        </thead>
        <tbody className="divide-y divide-slate-100">{children}</tbody>
      </table>
    </div>
  );
}

export function Modal({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  useEffect(() => {
    const h = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, [onClose]);
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4" onClick={onClose}>
      <div className="max-h-[90vh] w-full max-w-lg overflow-y-auto rounded-lg bg-white p-6 shadow-xl" onClick={(e) => e.stopPropagation()} role="dialog" aria-label={title}>
        <h2 className="mb-4 text-lg font-semibold">{title}</h2>
        {children}
      </div>
    </div>
  );
}

// Loads data once (and again on reload()). Keeps loading/error state so each page stays short.
export function useLoad<T>(loader: () => Promise<T>, deps: unknown[] = []) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [loading, setLoading] = useState(true);
  const [tick, setTick] = useState(0);
  useEffect(() => {
    let alive = true;
    setLoading(true);
    loader().then((d) => alive && (setData(d), setError(null)))
      .catch((e) => alive && setError(e))
      .finally(() => alive && setLoading(false));
    return () => { alive = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, tick]);
  return { data, error, loading, reload: () => setTick((t) => t + 1) };
}

// Run an action (button click) with loading + error handling
export function useAction() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  async function run<T>(fn: () => Promise<T>): Promise<T | undefined> {
    setBusy(true);
    setError(null);
    try { return await fn(); } catch (e) { setError(e); } finally { setBusy(false); }
  }
  return { busy, error, run, setError };
}
