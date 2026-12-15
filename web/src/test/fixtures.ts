import type { Decision, DecisionRow } from '../lib/types';

export function decision(over: Partial<DecisionRow> = {}): DecisionRow {
  return {
    session_id: 'S1', class: 'human', class_probs: { human: 0.9, scripted_bot: 0.04, llm_agent: 0.06 }, unknown_automation: false,
    trust: 82, fraud_p: 0.04, action: 'allow', amount: 1200,
    mandate: { status: 'none', max_amount: null, payee_listed: false, violations: [], would_pass: [] },
    reasons: [{ code: 'normal', text: 'Typing and pointer timing look like a person', weight: 0.4 }, { code: 'known', text: 'Payee is saved', weight: 0.9 }],
    would_pass: [], components: { actor: 0.9, risk: 0.1 }, latency_ms: 12.4,
    created_at: '2026-12-15T08:30:00Z', user_id: 'U0001', user_agent: 'Test',
    ...over,
  } as DecisionRow;
}

export const asDecision = (d: DecisionRow): Decision => d;

export function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } });
}
