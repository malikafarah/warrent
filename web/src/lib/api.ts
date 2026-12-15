import type { DecisionRow, LiveDecision, ScoreResult, SessionLog, StartResult, Stats } from "./types";

// Empty = same origin: Next.js proxies /api/* to the FastAPI service (see next.config.ts).
const BASE = process.env.NEXT_PUBLIC_API_URL ?? "";

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const r = await fetch(`${BASE}/api${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
  });
  if (!r.ok) throw new Error(`${r.status} ${path}`);
  return r.json() as Promise<T>;
}
const post = <T,>(path: string, body: unknown) => call<T>(path, { method: "POST", body: JSON.stringify(body) });

export const api = {
  stats: () => call<Stats>("/stats"),
  decisions: (limit = 25) => call<DecisionRow[]>(`/decisions?limit=${limit}`),
  demoSessions: () => call<Record<"human" | "honest_agent" | "hijacked_agent", SessionLog>>("/demo/sessions"),
  /** `now` pins the clock: demo sessions carry mandates issued at a synthetic time. */
  score: (s: SessionLog, now?: number) => post<ScoreResult>(`/score${now ? `?now=${now}` : ""}`, s),
  bank: {
    start: (b: { username: string; fingerprint: unknown; mandate?: string | null; intent?: string | null }) =>
      post<StartResult>("/bank/start", b),
    events: (session_id: string, events: unknown[]) => post<{ n: number }>("/bank/events", { session_id, events }),
    pay: (b: { session_id: string; payee: string; amount: number; events: unknown[] }) => post<LiveDecision>("/bank/pay", b),
  },
};

export function wsUrl(): string {
  if (process.env.NEXT_PUBLIC_WS_URL) return process.env.NEXT_PUBLIC_WS_URL;
  const { protocol, hostname, host, port } = window.location;
  const ws = protocol === "https:" ? "wss:" : "ws:";
  // `next dev` does not proxy WebSocket upgrades; talk to the API directly. Behind the reverse proxy, same origin.
  return port === "3000" ? `${ws}//${hostname}:8000/api/ws/decisions` : `${ws}//${host}/api/ws/decisions`;
}
