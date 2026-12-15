export type Action = "allow" | "step_up" | "hold" | "block";
export type ActorClass = "human" | "bot" | "agent" | "unknown_automation";

/** Mirrors api/schemas.py ScoreResult (the output spec of the brief). */
export interface ScoreResult {
  session_id: string;
  class: ActorClass;
  class_probs: Record<string, number>;
  novel: boolean;
  trust: number;
  fraud_p: number;
  action: Action;
  amount: number;
  thresholds: Record<string, number>;
  mandate_ok: boolean | null;
  reasons: string[];
  would_pass: string[];
  components: Record<string, number>;
  latency_ms: number;
}

export interface LiveDecision extends ScoreResult {
  type?: "decision";
  ts?: number;
  user_agent?: string;
}

export interface DecisionRow {
  session_id: string;
  created_at: string;
  user_id: string;
  actor_class: ActorClass;
  trust: number;
  action: Action;
  amount: number;
  latency_ms: number;
  mandate_ok: boolean | null;
  reasons: string[];
}

export interface Stats {
  total: number;
  by_action: Record<string, number>;
  by_class: Record<string, number>;
  latency_p50_ms: number | null;
  latency_p95_ms: number | null;
  with_reasons_pct: number | null;
}

export interface Payee { id: string; mcc: string }
export interface StartResult { session_id: string; user_id: string; payees: Payee[] }

/** A session as the scoring API takes it (see warrant/schema.py). */
export interface SessionLog {
  session_id: string;
  events: Record<string, unknown>[];
  [k: string]: unknown;
}
