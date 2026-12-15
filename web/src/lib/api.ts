import type { PhoneMessage, Scenario, Client, Decision, DecisionRow, Profile, Results, VolunteerInfo, WarrantEvent } from './types';

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, init);
  if (!res.ok) {
    let detail = `${res.status}`;
    try { const b = await res.json(); if (b && typeof b.detail === 'string') detail = b.detail; } catch { /* keep status */ }
    throw new ApiError(res.status, detail);
  }
  return (await res.json()) as T;
}

const post = <T>(path: string, body: unknown) =>
  call<T>(path, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body) });

export const api = {
  startSession: (b: { user_id: string; client: Client; mandate?: string; intent?: string; scenario?: Scenario; automation?: boolean; volunteer?: VolunteerInfo }) =>
    post<{ session_id: string; profile: Profile }>('/api/bank/session', b),
  sendEvents: (session_id: string, events: WarrantEvent[]) =>
    post<{ count: number }>('/api/bank/events', { session_id, events }),
  pay: (b: { session_id: string; payee: string; amount: number; events: WarrantEvent[] }) =>
    post<Decision>('/api/bank/pay', b),
  stepUp: (session_id: string, code: string) => post<{ paid: boolean }>('/api/bank/step-up', { session_id, code }),
  decisions: (q: { limit?: number; action?: string; actor?: string; cursor?: string }) => {
    const p = new URLSearchParams();
    for (const [k, v] of Object.entries(q)) if (v !== undefined && v !== '') p.set(k, String(v));
    return call<{ items: DecisionRow[]; next_cursor: string | null }>(`/api/decisions?${p}`);
  },
  decision: (id: string) => call<DecisionRow>(`/api/decisions/${encodeURIComponent(id)}`),
  phone: (user: string) => call<{ messages: PhoneMessage[] }>(`/api/phone/${encodeURIComponent(user)}`),
  results: () => call<Results>('/api/results'),
};
