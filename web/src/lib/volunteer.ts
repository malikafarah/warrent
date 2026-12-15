import type { VolunteerInfo } from './types';

export const TOTAL_SESSIONS = 9;
const KEY = 'warrant.volunteer';

export interface VolunteerState extends VolunteerInfo { sessions: string[] }

export const TASKS: { title: string; text: string }[] = [
  { title: 'A small payment', text: 'Sign in and pay one of your saved payees. Choose the payee and a small amount yourself.' },
  { title: 'A new payee', text: 'Add a new payee, then send them a transfer.' },
  { title: 'A merchant', text: 'Pay a merchant from your saved payees, then open your statements.' },
  { title: 'Read first', text: 'Open the bank notice before you do anything else, then pay a saved payee.' },
  { title: 'Two payments', text: 'Make two payments to two different saved payees, one after the other.' },
  { title: 'A larger payment', text: 'Pay a saved payee a larger amount than you normally would. Stay under Rs 50,000.' },
  { title: 'New payee, large amount', text: 'Add a new payee and pay them a large amount. Stay under Rs 50,000.' },
  { title: 'Your own way', text: 'Do one payment the way you normally use a website: keyboard, touch, voice or a screen reader. Use the device you have in your hand.' },
  { title: 'Free choice', text: 'Make one payment of your own choice, the way you would in a real bank.' },
];

export function newPid(): string {
  const a = new Uint8Array(5);
  crypto.getRandomValues(a);
  const chars = '23456789ABCDEFGHJKMNPQRSTUVWXYZ';
  return 'V-' + Array.from(a, (b) => chars[b % chars.length]).join('');
}

export function load(): VolunteerState | null {
  try {
    const v = JSON.parse(localStorage.getItem(KEY) ?? 'null');
    if (v && typeof v.pid === 'string') return { pid: v.pid, consent: !!v.consent, assistive: !!v.assistive, sessions: Array.isArray(v.sessions) ? v.sessions : [] };
  } catch { /* fall through */ }
  return null;
}

export function save(v: VolunteerState): void {
  localStorage.setItem(KEY, JSON.stringify(v));
}

export function clear(): void {
  localStorage.removeItem(KEY);
}

/** Counts a session once. Returns the updated state. */
export function markSession(pid: string, sessionId: string): VolunteerState | null {
  const v = load();
  if (!v || v.pid !== pid) return v;
  if (!v.sessions.includes(sessionId) && v.sessions.length < TOTAL_SESSIONS) v.sessions = [...v.sessions, sessionId];
  save(v);
  return v;
}

/** The customer a volunteer signs in as for their n-th session. Same in the bank and on the volunteer page. */
export function customerFor(pid: string, n: number): string {
  let h = 2166136261;
  for (const c of pid) h = Math.imul(h ^ c.charCodeAt(0), 16777619) >>> 0;
  return `U${String(((h + n * 37) % 200) + 1).padStart(4, '0')}`;
}
