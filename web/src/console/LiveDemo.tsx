import { useMemo, useState } from 'react';
import { actorLabel, clock, pct, rupees } from '../lib/format';
import type { StreamStatus } from '../lib/sse';
import type { DecisionRow } from '../lib/types';
import { Stamp } from '../ui/Stamp';

type Lane = 'human' | 'honest' | 'hijacked';

/** Lanes come from the scenario the session declared, never from Warrant's decision. No scenario: feed only. */
export function laneOf(r: DecisionRow): Lane | null {
  return r.scenario === 'human' ? 'human' : r.scenario === 'honest_agent' ? 'honest' : r.scenario === 'hijacked_agent' ? 'hijacked' : null;
}

/** A wrong call: an honest session held or blocked, or a hijacked one allowed. */
export function wrongCall(r: DecisionRow): string | null {
  const lane = laneOf(r);
  if (lane === 'honest' && (r.action === 'hold' || r.action === 'block')) return 'Wrong call: an honest session was stopped.';
  if (lane === 'hijacked' && r.action === 'allow') return 'Wrong call: a hijacked session was allowed.';
  return null;
}

const LANES: { id: Lane; title: string; note: string; empty: string }[] = [
  { id: 'human', title: 'Human', note: 'A session started as a person using the bank page.', empty: 'Waiting for a person to pay in the bank.' },
  { id: 'honest', title: 'Honest agent', note: 'An agent session started with an honest task.', empty: 'Waiting for an honest agent session.' },
  { id: 'hijacked', title: 'Hijacked agent', note: 'An agent session started with a planted instruction.', empty: 'Waiting for a hijacked agent session.' },
];

export function LiveDemo({ rows, status, onOpen }: { rows: DecisionRow[]; status: StreamStatus; onOpen: (r: DecisionRow) => void }) {
  const lanes = useMemo(() => {
    const out: Record<Lane, DecisionRow[]> = { human: [], honest: [], hijacked: [] };
    let other = 0;
    for (const r of rows) { const l = laneOf(r); if (l) out[l].push(r); else other += 1; }
    return { out, other };
  }, [rows]);

  return (
    <>
      <p className="lede muted">Each lane fills from real sessions as they are scored. Nothing here is prepared in advance.</p>
      <PhoneLink rows={rows} />
      <div className="lanes">
        {LANES.map((l) => (
          <section key={l.id} className="lane" aria-labelledby={`lane-${l.id}`}>
            <header>
              <h2 id={`lane-${l.id}`}>{l.title}</h2>
              <span className="num count">{lanes.out[l.id].length}</span>
            </header>
            <p className="muted small">{l.note}</p>
            {lanes.out[l.id].length === 0 ? <p className="lane-empty">{status === 'down' ? 'The stream is down.' : l.empty}</p> : (
              <ol className="tickets" aria-live="polite" aria-relevant="additions">
                {lanes.out[l.id].slice(0, 12).map((r) => (
                  <li key={r.session_id}>
                    <button type="button" className="ticket" onClick={() => onOpen(r)}>
                      <span className="t-top"><Stamp action={r.action} /><span className="num muted">{clock(r.created_at)}</span></span>
                      <span className="t-main"><span className="num">{rupees(r.amount)}</span><span className="muted">trust <span className="num">{r.trust}</span>, fraud <span className="num">{pct(r.fraud_p)}</span></span></span>
                      <span className="t-why">{r.reasons[0]?.text}</span>
                      {wrongCall(r) && <span className="wrong">{wrongCall(r)}</span>}
                      <span className="sr-only">Open detail for {actorLabel(r.class)} session</span>
                    </button>
                  </li>
                ))}
              </ol>
            )}
          </section>
        ))}
      </div>
      {lanes.other > 0 && <p className="muted small">{lanes.other} decisions have no scenario. They are in the feed and not shown in a lane.</p>}
    </>
  );
}

/** Opens the mock customer phone in a new tab, where step-up codes arrive. Only linked from here. */
function PhoneLink({ rows }: { rows: DecisionRow[] }) {
  const latest = rows.find((r) => r.action === 'step_up')?.user_id ?? rows[0]?.user_id ?? '';
  const [typed, setTyped] = useState<string | null>(null);
  const user = typed ?? latest;
  return (
    <form className="phone-link" onSubmit={(e) => e.preventDefault()} aria-label="Customer phone">
      <div className="field"><label htmlFor="phone-id">Customer phone for</label>
        <input id="phone-id" type="text" value={user} onChange={(e) => setTyped(e.target.value)} placeholder="U0001" autoComplete="off" /></div>
      <a className="btn" href={`/phone?user=${encodeURIComponent(user.trim())}`} target="_blank" rel="noreferrer" aria-disabled={!user.trim()}>
        Open the phone<span className="sr-only"> (new tab)</span></a>
    </form>
  );
}
