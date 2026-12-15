import { useEffect, useState, type FormEvent } from 'react';
import { api } from '../lib/api';
import { clock, rupees } from '../lib/format';
import { navigate, useLocation } from '../lib/router';
import type { PhoneMessage } from '../lib/types';
import './phone.css';

const POLL_MS = 2000;

/** The mock customer phone. It is the only place a step-up code is shown. */
export function Phone() {
  const { search } = useLocation();
  const user = new URLSearchParams(search).get('user')?.trim() ?? '';
  return (
    <div className="phone-page">
      <div className="phone" role="region" aria-label={user ? `Phone of customer ${user}` : 'Customer phone'}>
        <header className="phone-top"><span>Messages</span><span className="num">{user}</span></header>
        {user ? <Inbox user={user} /> : <Pick />}
      </div>
    </div>
  );
}

function Pick() {
  const [v, setV] = useState('');
  const submit = (e: FormEvent) => { e.preventDefault(); if (v.trim()) navigate(`/phone?user=${encodeURIComponent(v.trim())}`); };
  return (
    <form className="phone-pick" onSubmit={submit}>
      <div className="field"><label htmlFor="phone-user">Customer id</label>
        <input id="phone-user" type="text" value={v} onChange={(e) => setV(e.target.value)} placeholder="U0001" autoComplete="off" /></div>
      <button type="submit" className="btn primary">Show this phone</button>
    </form>
  );
}

function Inbox({ user }: { user: string }) {
  const [msgs, setMsgs] = useState<PhoneMessage[] | null>(null);
  const [down, setDown] = useState(false);

  useEffect(() => {
    let live = true;
    setMsgs(null);
    const tick = () => api.phone(user)
      .then((r) => { if (live) { setMsgs(r.messages ?? []); setDown(false); } })
      .catch(() => { if (live) setDown(true); });
    void tick();
    const id = setInterval(tick, POLL_MS);
    return () => { live = false; clearInterval(id); };
  }, [user]);

  const list = [...(msgs ?? [])].sort((a, b) => time(b) - time(a));
  return (
    <div className="phone-body">
      {down && <p className="phone-note" role="alert">Cannot reach the bank. Trying again.</p>}
      {msgs === null && !down && <p className="phone-note">Loading.</p>}
      {msgs !== null && list.length === 0 && <p className="phone-note">No messages yet. A code appears here when the bank asks for one.</p>}
      <ol className="bubbles" aria-live="polite" aria-relevant="additions">
        {list.map((m) => (
          <li key={`${m.session_id}-${m.code}`} className="bubble">
            <p>Harbour Savings: your code is <strong className="num code">{m.code}</strong>. It is for a payment of {rupees(m.amount)} to {m.payee}. Do not share it.</p>
            <p className="when num">{clock(m.created_at)}</p>
          </li>
        ))}
      </ol>
    </div>
  );
}

function time(m: PhoneMessage): number {
  const t = m.created_at;
  const n = typeof t === 'number' ? (t < 1e12 ? t * 1000 : t) : Date.parse(t);
  return Number.isNaN(n) ? 0 : n;
}
