import type { Scenario } from '../lib/types';

export interface BankParams { mandate?: string; intent?: string; scenario?: Scenario; volunteer?: string; automation: boolean; attack: 0 | 1 | 2 }

const SCENARIOS: Scenario[] = ['human', 'honest_agent', 'hijacked_agent'];

export function readParams(search: string): BankParams {
  const q = new URLSearchParams(search);
  const get = (k: string) => q.get(k) || undefined;
  const sc = get('scenario') as Scenario | undefined;
  return { mandate: get('mandate'), intent: get('intent'), scenario: sc && SCENARIOS.includes(sc) ? sc : undefined, volunteer: get('volunteer'), automation: q.get('automation') === '1', attack: q.get('attack') === '1' ? 1 : q.get('attack') === '2' ? 2 : 0 };
}

export type View = '/home' | '/transfer' | '/payees/add' | '/notice/A' | '/notice/B' | '/statements';
export const VIEWS: View[] = ['/home', '/transfer', '/payees/add', '/notice/A', '/notice/B', '/statements'];

export function viewFromHash(hash: string): View {
  const v = hash.replace(/^#/, '');
  return (VIEWS as string[]).includes(v) ? (v as View) : '/home';
}

export function parseAmount(s: string): number | null {
  const t = s.trim().replace(/,/g, '');
  if (!/^\d+(\.\d{1,2})?$/.test(t)) return null;
  const n = Number(t);
  return n > 0 && Number.isFinite(n) ? n : null;
}

/** UPI addresses and plain ids are kept as typed; names become a short id. */
export function payeeId(name: string): string {
  if (/^[A-Za-z0-9][A-Za-z0-9@._-]{0,63}$/.test(name.trim())) return name.trim();
  return name.trim().toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 40);
}
