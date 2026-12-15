// Mirrors src/warrant/contract.py. Change only together with docs/CONTRACT.md.
export type ActorClass = 'human' | 'scripted_bot' | 'llm_agent';
export type Action = 'allow' | 'step_up' | 'hold' | 'block';
export const ACTIONS: Action[] = ['allow', 'step_up', 'hold', 'block'];
export const ACTORS: ActorClass[] = ['human', 'scripted_bot', 'llm_agent'];

export type EventType =
  | 'page_view' | 'click' | 'keystroke' | 'form_submit' | 'api_call' | 'transaction'
  | 'mouse_move' | 'input' | 'paste' | 'probe' | 'canary';

export interface WarrantEvent {
  ts: number;
  type: EventType;
  path?: string | null;
  target?: string | null;
  x?: number | null;
  y?: number | null;
  key?: string | null;
  common_pair?: boolean | null;
  phase?: 'down' | 'up' | null;
  length?: number | null;
  variant?: 'A' | 'B' | null;
  dwell_ms?: number | null;
  amount?: number | null;
  payee?: string | null;
  new_payee?: boolean | null;
  mcc?: string | null;
}

export interface Client {
  user_agent: string;
  webdriver: boolean;
  screen: [number, number];
  viewport: [number, number];
  timezone: string;
  plugins: number;
  languages: number;
  touch: boolean;
}

export interface Reason { code: string; text: string; weight: number }

export interface MandateResult {
  status: 'none' | 'ok' | 'breach' | 'invalid';
  max_amount: number | null;
  payee_listed: boolean;
  violations: Reason[];
  would_pass: string[];
}

/** Decision as serialised by alias: the actor class is under "class". */
export interface Decision {
  session_id: string;
  class: ActorClass;
  class_probs: Record<string, number>;
  unknown_automation: boolean;
  trust: number;
  fraud_p: number;
  action: Action;
  amount: number;
  mandate: MandateResult;
  reasons: Reason[];
  would_pass: string[];
  components: Record<string, number>;
  latency_ms: number;
}

export type Scenario = 'human' | 'honest_agent' | 'hijacked_agent';

export interface DecisionRow extends Decision {
  scenario?: Scenario | null;
  created_at: string | number;
  user_id: string;
  user_agent: string;
}

export interface Payee { id: string; name: string; mcc: string }
export interface Profile { user_id: string; name: string; balance: number; payees: Payee[] }

export interface Metric {
  id: string;
  name: string;
  value: number | string | null;
  test_set: string | null;
  baseline: number | string | null;
  status: 'measured' | 'not attempted';
  origin?: 'real' | 'simulated';
  n?: number;
  groups?: number;
  ci95?: [number, number] | null;
  baseline_name?: string;
}

export interface Results {
  generated_at: string;
  dataset: Record<string, unknown>;
  metrics: Metric[];
  tables?: Record<string, unknown>;
  warnings?: string[];
  notes?: string[];
}

export interface VolunteerInfo { pid: string; consent: boolean; assistive: boolean }

export interface PhoneMessage { session_id: string; code: string; payee: string; amount: number; created_at: string | number }
