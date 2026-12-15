import type { Metric } from '../lib/types';

type Kind = 'rupees' | 'ms' | 'count' | 'share' | 'score';

export function kindOf(id: string): Kind {
  if (id.startsWith('cost.') || /^ablation\..*\.cost\.per_1000/.test(id)) return 'rupees';
  if (id.startsWith('latency.')) return 'ms';
  if (id.startsWith('mandate.breaches')) return 'count';
  if (id.startsWith('friction.') || id.startsWith('reasons.share')) return 'share';
  return 'score';
}

export function fmt(id: string, v: unknown): string {
  if (typeof v !== 'number' || Number.isNaN(v)) return v === null || v === undefined ? 'none' : String(v);
  switch (kindOf(id)) {
    case 'rupees': return `Rs ${Math.round(v).toLocaleString('en-IN')}`;
    case 'ms': return `${v.toFixed(1)} ms`;
    case 'count': return String(Math.round(v));
    case 'share': return `${(v * 100).toFixed(1)}%`;
    default: return v.toFixed(3);
  }
}

export function interval(m: Metric): string | null {
  const ci = m.ci95;
  return Array.isArray(ci) && ci.length === 2 ? `${fmt(m.id, ci[0])} to ${fmt(m.id, ci[1])}` : null;
}

export type Origin = 'real' | 'simulated' | 'other';

export function originOf(m: Metric): Origin {
  const o = m.origin ?? m.id.split('.').pop();
  return o === 'real' || o === 'simulated' ? o : 'other';
}

/** Metric id without the trailing origin. */
export const shortId = (m: Metric): string => m.id.replace(/\.(real|simulated)$/, '');

export function isAudit(m: Metric): boolean {
  const id = shortId(m);
  return id.startsWith('ablation.') || id.startsWith('leakage.');
}

/** Why a metric has no value, in plain words. */
export function missing(m: Metric): string {
  if (m.n === 0) return 'No sessions in this slice.';
  if (typeof m.n === 'number') return `Only one class in this slice (n = ${m.n}), so this cannot be computed.`;
  return /no sessions/i.test(m.test_set ?? '') ? 'No sessions in this slice.' : /one class/i.test(m.test_set ?? '') ? 'Only one class in this slice, so this cannot be computed.' : 'Not attempted.';
}
