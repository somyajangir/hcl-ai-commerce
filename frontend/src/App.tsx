// Page layout + routes. Menu items depend on the role, BUT the real security is in the backend:
// hiding a menu link only avoids confusion, the API still checks every call.
import { NavLink, Navigate, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { Me, useAuth } from "./auth";
import { Badge, Loading } from "./ui";
import Login from "./pages/Login";
import Register from "./pages/Register";
import Dashboard from "./pages/Dashboard";
import Catalogue from "./pages/Catalogue";
import Requisitions from "./pages/Requisitions";
import Approvals from "./pages/Approvals";
import PurchaseOrders from "./pages/PurchaseOrders";
import Invoices from "./pages/Invoices";
import Assistant from "./pages/Assistant";
import Ask from "./pages/Ask";
import Agents from "./pages/Agents";
import Documents from "./pages/Documents";
import Admin from "./pages/Admin";
import Reports from "./pages/Reports";

type Role = Me["role"];
const NAV: { to: string; text: string; roles: Role[] }[] = [
  { to: "/dashboard", text: "Dashboard", roles: ["BUYER", "APPROVER", "FINANCE", "MANAGER", "ADMIN"] },
  { to: "/catalogue", text: "Catalogue & Cart", roles: ["BUYER"] },
  { to: "/assistant", text: "Buying Assistant (AI)", roles: ["BUYER"] },
  { to: "/requisitions", text: "Requisitions", roles: ["BUYER", "APPROVER", "MANAGER", "ADMIN", "FINANCE"] },
  { to: "/approvals", text: "Approvals", roles: ["APPROVER", "MANAGER"] },
  { to: "/purchase-orders", text: "Purchase Orders", roles: ["BUYER", "FINANCE", "ADMIN", "MANAGER", "APPROVER"] },
  { to: "/invoices", text: "Invoices", roles: ["FINANCE", "ADMIN"] },
  { to: "/ask", text: "Ask ProcureHub (AI)", roles: ["BUYER", "APPROVER", "FINANCE"] },  // AI is limited to some roles to save tokens (AI_B_ROLES)
  { to: "/agents", text: "Agent Console (AI)", roles: ["MANAGER", "ADMIN"] },
  { to: "/documents", text: "Knowledge Documents", roles: ["ADMIN"] },
  { to: "/reports", text: "Reports", roles: ["ADMIN", "MANAGER", "FINANCE"] },
  { to: "/admin", text: "Administration", roles: ["ADMIN"] },
];

// May this person open this address? Same lists as the menu. (The server checks again on every call.)
function allowed(me: Me, path: string): boolean {
  const entry = NAV.find((n) => path === n.to || path.startsWith(n.to + "/"));
  if (!entry) return true;
  if (entry.roles.includes(me.role)) return entry.to !== "/invoices" || me.role === "FINANCE" || me.role === "ADMIN";
  return entry.to === "/invoices" && me.approver_level === "FINANCE_CONTROLLER";
}

function Shell({ children }: { children: React.ReactNode }) {
  const { me, logout } = useAuth();
  const nav = useNavigate();
  if (!me) return null;
  const items = NAV.filter((n) => n.roles.includes(me.role) && !(n.to === "/invoices" && me.role !== "FINANCE" && me.role !== "ADMIN" && me.approver_level !== "FINANCE_CONTROLLER"));
  // a Finance controller is an APPROVER who may also work on invoices
  if (me.approver_level === "FINANCE_CONTROLLER" && !items.some((i) => i.to === "/invoices")) items.splice(5, 0, NAV.find((n) => n.to === "/invoices")!);
  return (
    <div className="flex min-h-screen">
      <aside className="hidden w-60 shrink-0 flex-col bg-slate-900 text-slate-200 md:flex">
        <div className="px-5 py-5 text-lg font-semibold text-white">ProcureHub</div>
        <nav className="flex-1 space-y-1 px-3">
          {items.map((n) => (
            <NavLink key={n.to} to={n.to}
              className={({ isActive }) => `block rounded-md px-3 py-2 text-sm ${isActive ? "bg-indigo-600 text-white" : "hover:bg-slate-800"}`}>
              {n.text}
            </NavLink>
          ))}
        </nav>
        <p className="px-5 py-4 text-xs text-slate-500">Demo build. Sample data, sandbox payments, simulated GSTIN check.</p>
      </aside>
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 bg-white px-6 py-3">
          <div className="flex items-center gap-2 text-sm">
            <span className="font-medium">{me.organization.name}</span>
            {me.organization.status !== "ACTIVE" && <Badge value="PENDING_VERIFICATION" />}
          </div>
          <div className="flex items-center gap-3 text-sm">
            <span className="text-slate-600">{me.name} <span className="text-slate-400">· {me.approver_level ? me.approver_level.replace("_", " ").toLowerCase() : me.role.toLowerCase()}</span></span>
            <button className="rounded-md border border-slate-300 px-3 py-1 text-slate-700 hover:bg-slate-50" onClick={() => { logout(); nav("/login"); }}>Sign out</button>
          </div>
        </header>
        <nav className="flex gap-1 overflow-x-auto border-b border-slate-200 bg-white px-3 py-2 md:hidden">
          {items.map((n) => <NavLink key={n.to} to={n.to} className={({ isActive }) => `whitespace-nowrap rounded px-3 py-1 text-sm ${isActive ? "bg-indigo-600 text-white" : "text-slate-600"}`}>{n.text}</NavLink>)}
        </nav>
        {me.organization.status !== "ACTIVE" && (
          <div className="bg-amber-50 px-6 py-2 text-sm text-amber-900">Your company is pending verification. Prices are hidden and requisitions cannot be submitted yet.</div>
        )}
        <main className="mx-auto w-full max-w-6xl flex-1 px-6 py-6">{children}</main>
      </div>
    </div>
  );
}

function Protected({ children }: { children: React.ReactNode }) {
  const { me, loading } = useAuth();
  if (loading) return <Loading />;
  const { pathname } = useLocation();
  if (!me) return <Navigate to="/login" replace />;
  if (!allowed(me, pathname)) return <Navigate to="/dashboard" replace />;      // e.g. a buyer opening /approvals
  return <Shell>{children}</Shell>;
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/register" element={<Register />} />
      <Route path="/dashboard" element={<Protected><Dashboard /></Protected>} />
      <Route path="/catalogue" element={<Protected><Catalogue /></Protected>} />
      <Route path="/assistant" element={<Protected><Assistant /></Protected>} />
      <Route path="/requisitions" element={<Protected><Requisitions /></Protected>} />
      <Route path="/requisitions/:id" element={<Protected><Requisitions /></Protected>} />
      <Route path="/approvals" element={<Protected><Approvals /></Protected>} />
      <Route path="/purchase-orders" element={<Protected><PurchaseOrders /></Protected>} />
      <Route path="/purchase-orders/:id" element={<Protected><PurchaseOrders /></Protected>} />
      <Route path="/invoices" element={<Protected><Invoices /></Protected>} />
      <Route path="/ask" element={<Protected><Ask /></Protected>} />
      <Route path="/agents" element={<Protected><Agents /></Protected>} />
      <Route path="/documents" element={<Protected><Documents /></Protected>} />
      <Route path="/reports" element={<Protected><Reports /></Protected>} />
      <Route path="/admin" element={<Protected><Admin /></Protected>} />
      <Route path="*" element={<Navigate to="/dashboard" replace />} />
    </Routes>
  );
}
