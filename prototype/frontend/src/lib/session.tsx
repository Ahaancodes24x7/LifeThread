import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { get, post } from "./http";

export interface SessionInfo {
  signed_in: boolean;
  dev: boolean;
  user_id?: string;
  name?: string;
  recent_auth?: boolean;
}

interface Ctx {
  session: SessionInfo | null; // null while loading
  refresh: () => Promise<SessionInfo>;
  logout: () => Promise<void>;
  devCode: string | null;
  showDevCode: (c: string | null) => void;
}

const SessionCtx = createContext<Ctx>(null as unknown as Ctx);

export function SessionProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<SessionInfo | null>(null);
  const [devCode, setDevCode] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      const s = await get<SessionInfo>("/api/auth/session");
      setSession(s);
      return s;
    } catch {
      const s = { signed_in: false, dev: false };
      setSession(s);
      return s;
    }
  }, []);

  const logout = useCallback(async () => {
    await post("/api/auth/logout").catch(() => undefined);
    setSession((s) => ({ signed_in: false, dev: s?.dev ?? false }));
  }, []);

  useEffect(() => { void refresh(); }, [refresh]);

  return (
    <SessionCtx.Provider value={{ session, refresh, logout, devCode, showDevCode: setDevCode }}>
      {children}
    </SessionCtx.Provider>
  );
}

export const useSession = () => useContext(SessionCtx);

/** Graph data stays on the device, partitioned per account so people sharing a browser don't see each other's. */
export const storeKey = (userId?: string) => `lifethread.graph.v1:${userId ?? "guest"}`;

/** One-shot message shown on the next page (e.g. "Welcome to LifeThread"). In memory only. */
let flashMsg: string | null = null;
export const setFlash = (m: string | null) => { flashMsg = m; };
export function useFlash(): string | null {
  const [f] = useState(() => flashMsg);
  // cleared after the page settles (StrictMode mounts twice in dev, so not on first mount)
  useEffect(() => { const t = setTimeout(() => { flashMsg = null; }, 0); return () => clearTimeout(t); }, []);
  return f;
}
