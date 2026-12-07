// Keeps "who is logged in" for the whole app (React context).
import { createContext, ReactNode, useCallback, useContext, useEffect, useState } from "react";
import { api, getToken, setToken } from "./api";

export interface CostCenter { id: number; code: string; name: string; annual_budget: string; spent: string; remaining: string }
export interface Me {
  id: number; name: string; email: string; role: "BUYER" | "APPROVER" | "FINANCE" | "MANAGER" | "ADMIN";
  approver_level: string | null; cost_center_id: number | null;
  organization: { id: number; name: string; status: string; code: string; gstin: string; payment_terms_days: number;
                  credit_limit: string; credit_available: string };
  cost_centers: CostCenter[];
}

interface AuthState {
  me: Me | null; loading: boolean;
  login: (email: string, password: string) => Promise<string>;   // returns the page to open
  logout: () => void; refresh: () => Promise<void>;
}
const Ctx = createContext<AuthState>(null as unknown as AuthState);
export const useAuth = () => useContext(Ctx);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<Me | null>(null);
  const [loading, setLoading] = useState(!!getToken());

  const refresh = useCallback(async () => {
    if (!getToken()) { setMe(null); setLoading(false); return; }
    try { setMe(await api.get<Me>("/auth/me")); } catch { setMe(null); setToken(null); } finally { setLoading(false); }
  }, []);
  useEffect(() => { refresh(); }, [refresh]);

  const login = async (email: string, password: string) => {
    const res = await api.post("/auth/login", { email, password });
    setToken(res.access_token);
    await refresh();
    return res.home as string;
  };
  const logout = () => { setToken(null); setMe(null); };
  return <Ctx.Provider value={{ me, loading, login, logout, refresh }}>{children}</Ctx.Provider>;
}
