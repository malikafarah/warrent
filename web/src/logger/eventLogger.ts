import type { EventType, WarrantEvent } from '../lib/types';

export interface LoggerOptions {
  /** Sends one batch. Must reject on failure so the batch is kept. */
  send: (events: WarrantEvent[]) => Promise<unknown>;
  /** False until there is a session to send to; events are kept meanwhile. */
  canSend?: () => boolean;
  /** Milliseconds since session start. Default: performance.now(). */
  now?: () => number;
  flushMs?: number;
  moveMs?: number;
  maxPending?: number;
}

export type Draft = Omit<WarrantEvent, 'ts' | 'type'> & { ts?: number };

const MASK = '*';

export function isPasswordField(el: EventTarget | null): boolean {
  return el instanceof HTMLInputElement && el.type === 'password';
}

function targetId(el: EventTarget | null): string | null {
  if (!(el instanceof Element)) return null;
  const hit = el.closest('[id],[data-go],[name]');
  if (!hit) return null;
  return hit.id || hit.getAttribute('data-go') || hit.getAttribute('name');
}

export class EventLogger {
  private pending: WarrantEvent[] = [];
  private inflight: Promise<boolean> | null = null;
  private lastMove = -Infinity;
  private typed = new WeakSet<EventTarget>();
  private timer: ReturnType<typeof setInterval> | undefined;
  private readonly o: Required<Omit<LoggerOptions, 'canSend'>> & Pick<LoggerOptions, 'canSend'>;

  constructor(o: LoggerOptions) {
    this.o = { now: () => performance.now(), flushMs: 2000, moveMs: 16, maxPending: 20_000, ...o };
  }

  get size(): number { return this.pending.length; }

  record(type: EventType, d: Draft = {}): void {
    const ts = Math.max(0, Math.round((d.ts ?? this.o.now()) * 1000) / 1000);
    if (type === 'mouse_move') {
      if (ts - this.lastMove < this.o.moveMs) return;
      this.lastMove = ts;
    }
    this.pending.push({ ...d, ts, type });
    if (this.pending.length > this.o.maxPending) this.pending.splice(0, this.pending.length - this.o.maxPending);
  }

  /** Takes everything pending (for a request that carries its own events). Give it back with requeue on failure. */
  drain(): WarrantEvent[] {
    return this.pending.splice(0);
  }

  requeue(events: WarrantEvent[]): void {
    this.pending.unshift(...events);
  }

  flush(): Promise<boolean> {
    if (this.inflight) return this.inflight;
    if (!this.pending.length || (this.o.canSend && !this.o.canSend())) return Promise.resolve(true);
    const batch = this.pending.splice(0);
    this.inflight = this.o.send(batch).then(
      () => true,
      () => { this.requeue(batch); return false; },
    ).finally(() => { this.inflight = null; });
    return this.inflight;
  }

  start(): () => void {
    this.timer = setInterval(() => { void this.flush(); }, this.o.flushMs);
    return () => { clearInterval(this.timer); this.timer = undefined; };
  }

  /** Listens on the document. Returns a function that removes the listeners. */
  attach(doc: Document = document): () => void {
    const on = <K extends keyof DocumentEventMap>(t: K, f: (e: DocumentEventMap[K]) => void) => {
      doc.addEventListener(t, f as EventListener, true);
      return () => doc.removeEventListener(t, f as EventListener, true);
    };
    const offs = [
      on('mousemove', (e) => this.record('mouse_move', { x: Math.round(e.clientX), y: Math.round(e.clientY) })),
      on('click', (e) => this.record('click', { target: targetId(e.target), x: Math.round(e.clientX), y: Math.round(e.clientY) })),
      on('keydown', (e) => {
        this.typed.add(e.target as EventTarget);
        this.record('keystroke', { target: targetId(e.target), phase: 'down', key: isPasswordField(e.target) ? MASK : e.key });
      }),
      on('keyup', (e) => this.record('keystroke', { target: targetId(e.target), phase: 'up', key: isPasswordField(e.target) ? MASK : e.key })),
      on('paste', (e) => {
        this.typed.add(e.target as EventTarget);
        this.record('paste', { target: targetId(e.target), length: e.clipboardData?.getData('text').length ?? null });
      }),
      on('input', (e) => {
        const t = e.target;
        if (!(t instanceof HTMLInputElement || t instanceof HTMLTextAreaElement)) return;
        // Typing and pasting already have their own events. A value set without either is a fill.
        if (this.typed.has(t)) { this.typed.delete(t); return; }
        this.record('input', { target: targetId(t), length: t.value.length });
      }),
      on('submit', (e) => this.record('form_submit', { target: targetId(e.target) })),
    ];
    return () => offs.forEach((f) => f());
  }
}
