export const rupees = (n: number | null | undefined): string =>
  n === null || n === undefined || Number.isNaN(n) ? 'none' : `Rs ${n.toLocaleString('en-IN', { maximumFractionDigits: 2 })}`;

export const pct = (p: number): string => `${(p * 100).toFixed(p < 0.1 && p > 0 ? 1 : 0)}%`;

export function clock(t: string | number): string {
  const d = typeof t === 'number' ? new Date(t < 1e12 ? t * 1000 : t) : new Date(t);
  return Number.isNaN(d.getTime()) ? '' : d.toLocaleTimeString('en-GB', { hour12: false });
}

export const actorLabel = (a: string): string =>
  ({ human: 'Human', scripted_bot: 'Scripted bot', llm_agent: 'LLM agent' } as Record<string, string>)[a] ?? a;

export const actionLabel = (a: string): string =>
  ({ allow: 'Allow', step_up: 'Step up', hold: 'Hold', block: 'Block' } as Record<string, string>)[a] ?? a;
