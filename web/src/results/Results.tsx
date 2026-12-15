import { useEffect, useState } from 'react';
import { api, ApiError } from '../lib/api';
import type { Metric, Results as R } from '../lib/types';
import { Shell } from '../ui/Shell';
import './results.css';

type State = { kind: 'loading' } | { kind: 'empty' } | { kind: 'error'; msg: string } | { kind: 'ok'; data: R };

const show = (v: unknown): string => (v === null || v === undefined ? 'none' : typeof v === 'number' ? String(Math.round(v * 10000) / 10000) : String(v));

export function Results() {
  const [s, setS] = useState<State>({ kind: 'loading' });
  useEffect(() => {
    let live = true;
    api.results()
      .then((data) => live && setS({ kind: 'ok', data }))
      .catch((e: unknown) => live && setS(e instanceof ApiError && e.status === 404 ? { kind: 'empty' } : { kind: 'error', msg: e instanceof Error ? e.message : 'unknown' }));
    return () => { live = false; };
  }, []);

  return (
    <Shell current="results">
      <h1>Results</h1>
      {s.kind === 'loading' && <p className="muted pad">Loading results.</p>}
      {s.kind === 'empty' && (
        <div className="empty">
          <h2>No results yet</h2>
          <p>The evaluation has not written its results file. When it has, each metric appears here with its value, the test set it was measured on and its baseline.</p>
        </div>
      )}
      {s.kind === 'error' && <p className="banner" role="alert">Could not load results: {s.msg}</p>}
      {s.kind === 'ok' && <Table data={s.data} />}
    </Shell>
  );
}

function Table({ data }: { data: R }) {
  const when = new Date(data.generated_at);
  const counts = Object.entries(data.dataset ?? {});
  return (
    <>
      <p className="muted pad">Generated {Number.isNaN(when.getTime()) ? data.generated_at : when.toLocaleString('en-GB')}. Real and simulated sessions are never merged into one number.</p>
      {(data.metrics ?? []).length === 0 ? <p className="empty">The results file has no metrics.</p> : (
        <div className="tablewrap">
          <table className="results">
            <caption className="sr-only">Metrics</caption>
            <thead><tr><th scope="col">Metric</th><th scope="col" className="num">Value</th><th scope="col">Test set</th><th scope="col" className="num">Baseline</th></tr></thead>
            <tbody>{(data.metrics ?? []).map((m) => <MetricRow key={m.id} m={m} />)}</tbody>
          </table>
        </div>
      )}
      {counts.length > 0 && (
        <section aria-labelledby="ds" className="dataset">
          <h2 id="ds">Dataset</h2>
          <dl className="kv">
            {counts.map(([k, v]) => (
              <div key={k} className="kvrow"><dt>{k}</dt><dd className="num">{typeof v === 'object' && v !== null ? Object.entries(v as Record<string, unknown>).map(([a, b]) => `${a} ${show(b)}`).join(', ') : show(v)}</dd></div>
            ))}
          </dl>
        </section>
      )}
    </>
  );
}

function MetricRow({ m }: { m: Metric }) {
  const none = m.status === 'not attempted';
  return (
    <tr>
      <th scope="row"><span className="mname">{m.name}</span><span className="mono muted mid">{m.id}</span></th>
      {none ? <td className="num na" colSpan={3}>Not attempted</td> : (
        <>
          <td className="num strong">{show(m.value)}</td>
          <td>{m.test_set ?? 'none'}</td>
          <td className="num">{show(m.baseline)}</td>
        </>
      )}
    </tr>
  );
}
