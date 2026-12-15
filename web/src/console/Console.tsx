import { useMemo, useState } from 'react';
import { actionLabel, actorLabel, clock, rupees } from '../lib/format';
import { Link, useLocation } from '../lib/router';
import { ACTIONS, ACTORS, type DecisionRow } from '../lib/types';
import { Drawer } from '../ui/Drawer';
import { Stamp } from '../ui/Stamp';
import { Shell } from '../ui/Shell';
import { Detail } from './Detail';
import { LiveDemo } from './LiveDemo';
import { useFeed } from './useFeed';
import './console.css';

export function Console() {
  const { search } = useLocation();
  const view = new URLSearchParams(search).get('view') === 'live' ? 'live' : 'feed';
  const feed = useFeed();
  const [open, setOpen] = useState<DecisionRow | null>(null);

  return (
    <Shell current="console">
      <div className="console">
        <header className="console-head">
          <h1>{view === 'live' ? 'Live demo' : 'Decision feed'}</h1>
          <nav aria-label="Console views" className="views">
            <Link to="/console" aria-current={view === 'feed' ? 'page' : undefined}>Feed</Link>
            <Link to="/console?view=live" aria-current={view === 'live' ? 'page' : undefined}>Live demo</Link>
          </nav>
          <p className={`conn ${feed.status}`} role="status">
            <span className="dot" aria-hidden="true" />
            {feed.status === 'live' ? 'Receiving live' : feed.status === 'connecting' ? 'Connecting' : 'Stream down, retrying'}
          </p>
        </header>
        {feed.error && <p className="banner" role="alert">Could not load recent decisions: {feed.error}</p>}
        {view === 'feed' ? <FeedView feed={feed} onOpen={setOpen} /> : <LiveDemo rows={feed.rows} status={feed.status} onOpen={setOpen} />}
      </div>
      <Drawer open={!!open} onClose={() => setOpen(null)} title={open ? `Session ${open.session_id.slice(0, 12)}` : ''}>
        {open && <Detail d={open} />}
      </Drawer>
    </Shell>
  );
}

function FeedView({ feed, onOpen }: { feed: ReturnType<typeof useFeed>; onOpen: (r: DecisionRow) => void }) {
  const [action, setAction] = useState('');
  const [actor, setActor] = useState('');
  const [q, setQ] = useState('');
  const rows = useMemo(() => feed.rows.filter((r) =>
    (!action || r.action === action) && (!actor || r.class === actor) &&
    (!q || r.session_id.includes(q.trim()) || r.user_id.toLowerCase().includes(q.trim().toLowerCase()))), [feed.rows, action, actor, q]);

  return (
    <>
      <form className="filters" role="search" aria-label="Filter decisions" onSubmit={(e) => e.preventDefault()}>
        <div className="field"><label htmlFor="f-action">Action</label>
          <select id="f-action" value={action} onChange={(e) => setAction(e.target.value)}>
            <option value="">All actions</option>{ACTIONS.map((a) => <option key={a} value={a}>{actionLabel(a)}</option>)}
          </select></div>
        <div className="field"><label htmlFor="f-actor">Class</label>
          <select id="f-actor" value={actor} onChange={(e) => setActor(e.target.value)}>
            <option value="">All classes</option>{ACTORS.map((a) => <option key={a} value={a}>{actorLabel(a)}</option>)}
          </select></div>
        <div className="field grow"><label htmlFor="f-q">Customer or session</label>
          <input id="f-q" type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="U0042 or part of a session id" /></div>
        <p className="count muted" aria-live="polite">{rows.length} of {feed.rows.length} shown</p>
      </form>

      {feed.loading ? <p className="empty">Loading decisions.</p> : rows.length === 0 ? (
        <div className="empty">
          <h2>{feed.rows.length ? 'No decisions match these filters' : 'No decisions yet'}</h2>
          <p>{feed.rows.length ? 'Clear a filter to see the rest.' : 'Decisions appear here the moment a session pays in the bank. Open the bank in another tab and make a payment.'}</p>
          {!feed.rows.length && <Link className="btn" to="/bank">Open the bank</Link>}
        </div>
      ) : (
        <div className="tablewrap">
          <table className="ledger">
            <caption className="sr-only">Decisions, newest first. Select a row to see the detail.</caption>
            <thead><tr>
              <th scope="col">Time</th><th scope="col">Action</th><th scope="col">Class</th><th scope="col" className="num">Trust</th>
              <th scope="col" className="num">Amount</th><th scope="col">Customer</th><th scope="col" className="hide-s">Main reason</th><th scope="col"><span className="sr-only">Detail</span></th>
            </tr></thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.session_id} className={`row-${r.action}`}>
                  <td className="num time" data-label="Time">{clock(r.created_at)}</td>
                  <td data-label="Action"><Stamp action={r.action} /></td>
                  <td data-label="Class">{actorLabel(r.class)}</td>
                  <td className="num" data-label="Trust">{r.trust}</td>
                  <td className="num" data-label="Amount">{rupees(r.amount)}</td>
                  <td className="num" data-label="Customer">{r.user_id}</td>
                  <td className="hide-s reason" data-label="Reason">{r.reasons[0]?.text}</td>
                  <td className="act"><button type="button" className="btn quiet" onClick={() => onOpen(r)} aria-label={`Open detail for ${r.user_id} at ${clock(r.created_at)}, ${actionLabel(r.action)}`}>Detail</button></td>
                </tr>
              ))}
            </tbody>
          </table>
          {feed.more && <p className="more"><button type="button" className="btn" onClick={feed.loadMore}>Load older decisions</button></p>}
        </div>
      )}
    </>
  );
}
