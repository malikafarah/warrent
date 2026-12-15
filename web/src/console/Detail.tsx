import { costTable } from '../lib/cost';
import { actorLabel, clock, pct, rupees } from '../lib/format';
import type { DecisionRow } from '../lib/types';
import { Stamp } from '../ui/Stamp';

const MANDATE_TEXT: Record<string, string> = {
  none: 'No mandate was presented.',
  ok: 'The payments are inside the mandate.',
  breach: 'The payments go outside the mandate.',
  invalid: 'The mandate is not valid.',
};

export function Detail({ d }: { d: DecisionRow }) {
  const reasons = [...d.reasons].sort((a, b) => Math.abs(b.weight) - Math.abs(a.weight));
  const probs = Object.entries(d.class_probs).sort((a, b) => b[1] - a[1]);
  const comps = Object.entries(d.components).sort((a, b) => Math.abs(b[1]) - Math.abs(a[1]));
  const costs = costTable(d.amount, d.fraud_p);
  const best = costs.reduce((m, c) => (c.expected < m.expected ? c : m));

  return (
    <div className="detail">
      <section aria-labelledby="d-sum" className="d-sum">
        <h3 id="d-sum" className="sr-only">Summary</h3>
        <div className="d-verdict">
          <Stamp action={d.action} />
          <span className="d-trust"><span className="num">{d.trust}</span><span className="muted"> trust out of 100</span></span>
        </div>
        <dl className="kv">
          <dt>Class</dt><dd>{actorLabel(d.class)}{d.unknown_automation && ' (unknown automation)'}</dd>
          <dt>Fraud probability</dt><dd className="num">{pct(d.fraud_p)}</dd>
          <dt>Amount scored</dt><dd className="num">{rupees(d.amount)}</dd>
          <dt>Customer</dt><dd className="num">{d.user_id}</dd>
          <dt>Session</dt><dd className="num break">{d.session_id}</dd>
          <dt>Time</dt><dd className="num">{clock(d.created_at)}</dd>
          <dt>Scored in</dt><dd className="num">{d.latency_ms.toFixed(1)} ms</dd>
          <dt>Browser</dt><dd className="break">{d.user_agent || 'not sent'}</dd>
        </dl>
      </section>

      <section aria-labelledby="d-man">
        <h3 id="d-man">Mandate check</h3>
        <p><strong>{MANDATE_TEXT[d.mandate.status] ?? d.mandate.status}</strong></p>
        <dl className="kv">
          <dt>Spending cap</dt><dd className="num">{rupees(d.mandate.max_amount)}</dd>
          <dt>Payee on the mandate</dt><dd>{d.mandate.payee_listed ? 'Yes' : 'No'}</dd>
        </dl>
        {d.mandate.violations.length > 0 && (
          <ul className="plain">{d.mandate.violations.map((v) => <li key={v.code}>{v.text}</li>)}</ul>
        )}
        {d.mandate.would_pass.length > 0 && (
          <>
            <p className="muted small">To pass the mandate:</p>
            <ul className="plain">{d.mandate.would_pass.map((w) => <li key={w}>{w}</li>)}</ul>
          </>
        )}
      </section>

      <section aria-labelledby="d-rea">
        <h3 id="d-rea">Reasons, strongest first</h3>
        <ol className="reasons">
          {reasons.map((r) => (
            <li key={r.code}>
              <span>{r.text}</span>
              <span className="num muted">{r.weight >= 0 ? '+' : '-'}{Math.abs(r.weight).toFixed(2)}</span>
            </li>
          ))}
        </ol>
      </section>

      <section aria-labelledby="d-pass">
        <h3 id="d-pass">What would pass</h3>
        {d.would_pass.length ? <ul className="plain">{d.would_pass.map((w) => <li key={w}>{w}</li>)}</ul> : <p className="muted">Nothing to change. This payment passes as it is.</p>}
      </section>

      <section aria-labelledby="d-cls">
        <h3 id="d-cls">Class probabilities</h3>
        <table className="mini">
          <tbody>
            {probs.map(([k, v]) => (
              <tr key={k}>
                <th scope="row">{actorLabel(k)}</th>
                <td className="num">{pct(v)}</td>
                <td className="bar-cell" aria-hidden="true"><span className="bar" style={{ width: `${Math.round(v * 100)}%` }} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      <section aria-labelledby="d-cmp">
        <h3 id="d-cmp">Components</h3>
        <table className="mini">
          <caption className="sr-only">Score components</caption>
          <tbody>{comps.map(([k, v]) => <tr key={k}><th scope="row" className="mono">{k}</th><td className="num">{v.toFixed(3)}</td></tr>)}</tbody>
        </table>
      </section>

      <section aria-labelledby="d-cost">
        <h3 id="d-cost">Cost of each action on this payment</h3>
        <table className="mini cost">
          <thead><tr><th scope="col">Action</th><th scope="col" className="num">If fraud</th><th scope="col" className="num">If genuine</th><th scope="col" className="num">Expected</th></tr></thead>
          <tbody>
            {costs.map((c) => (
              <tr key={c.action} className={c.action === best.action ? 'best' : undefined}>
                <th scope="row"><Stamp action={c.action} /></th>
                <td className="num">{rupees(c.ifFraud)}</td><td className="num">{rupees(c.ifLegit)}</td>
                <td className="num">{rupees(c.expected)}{c.action === best.action && <span className="sr-only"> (lowest)</span>}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="muted small">Lowest expected cost is marked. Expected = fraud probability x cost if fraud + (1 - fraud probability) x cost if genuine.</p>
      </section>
    </div>
  );
}
