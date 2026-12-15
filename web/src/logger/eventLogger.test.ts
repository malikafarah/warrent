import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { EventLogger } from './eventLogger';
import type { WarrantEvent } from '../lib/types';

let t = 0;
const now = () => t;

function make(send: (e: WarrantEvent[]) => Promise<unknown>, extra = {}) {
  return new EventLogger({ send, now, ...extra });
}

describe('record', () => {
  beforeEach(() => { t = 0; });

  it('uses the contract shape with millisecond timestamps', () => {
    const l = make(async () => {});
    t = 1234.5;
    l.record('click', { target: 'login', x: 3, y: 4 });
    const [e] = l.drain();
    expect(e).toEqual({ ts: 1234.5, type: 'click', target: 'login', x: 3, y: 4 });
  });

  it('throttles mouse moves to about 16 ms', () => {
    const l = make(async () => {});
    for (t = 0; t <= 100; t += 4) l.record('mouse_move', { x: t, y: 0 });
    const moves = l.drain();
    expect(moves.map((m) => m.ts)).toEqual([0, 16, 32, 48, 64, 80, 96]);
  });

  it('does not throttle other events', () => {
    const l = make(async () => {});
    l.record('click', {}); l.record('click', {});
    expect(l.drain()).toHaveLength(2);
  });
});

describe('batching', () => {
  beforeEach(() => { vi.useFakeTimers(); t = 0; });
  afterEach(() => vi.useRealTimers());

  it('sends a batch about every 2 seconds', async () => {
    const send = vi.fn(async (_b: WarrantEvent[]) => {});
    const l = make(send);
    const stop = l.start();
    l.record('click', {});
    await vi.advanceTimersByTimeAsync(1900);
    expect(send).not.toHaveBeenCalled();
    await vi.advanceTimersByTimeAsync(200);
    expect(send).toHaveBeenCalledTimes(1);
    expect(send.mock.calls[0]![0]).toHaveLength(1);
    await vi.advanceTimersByTimeAsync(2000);
    expect(send).toHaveBeenCalledTimes(1);
    stop();
  });

  it('keeps events for retry in order when a send fails, with no loss or duplicates', async () => {
    const seen: WarrantEvent[][] = [];
    let fail = true;
    const l = make(async (b) => { seen.push(b); if (fail) throw new Error('down'); });
    l.record('click', { target: 'a' });
    expect(await l.flush()).toBe(false);
    l.record('click', { target: 'b' });
    fail = false;
    expect(await l.flush()).toBe(true);
    expect(await l.flush()).toBe(true);
    expect(seen).toHaveLength(2);
    expect(seen[1]!.map((e) => e.target)).toEqual(['a', 'b']);
    expect(l.size).toBe(0);
  });

  it('does not send twice at once', async () => {
    let release!: () => void;
    const send = vi.fn(() => new Promise<void>((r) => { release = r; }));
    const l = make(send);
    l.record('click', {});
    const p1 = l.flush();
    l.record('click', {});
    const p2 = l.flush();
    expect(send).toHaveBeenCalledTimes(1);
    release();
    await Promise.all([p1, p2]);
    expect(l.size).toBe(1);
  });

  it('waits until there is a session', async () => {
    let ready = false;
    const send = vi.fn(async (_b: WarrantEvent[]) => {});
    const l = make(send, { canSend: () => ready });
    l.record('click', {});
    await l.flush();
    expect(send).not.toHaveBeenCalled();
    ready = true;
    await l.flush();
    expect(send).toHaveBeenCalledTimes(1);
  });

  it('gives drained events back on failure', () => {
    const l = make(async () => {});
    l.record('click', { target: 'a' });
    const got = l.drain();
    l.record('click', { target: 'b' });
    l.requeue(got);
    expect(l.drain().map((e) => e.target)).toEqual(['a', 'b']);
  });
});

describe('DOM capture', () => {
  let l: EventLogger;
  let off: () => void;
  beforeEach(() => {
    t = 0;
    document.body.innerHTML = '<form id="f"><input id="username"><input id="password" type="password"></form>';
    l = make(async () => {});
    off = l.attach(document);
  });
  afterEach(() => off());

  const key = (el: Element, type: 'keydown' | 'keyup', k: string) =>
    el.dispatchEvent(new KeyboardEvent(type, { key: k, bubbles: true }));

  it('masks keys in password fields only', () => {
    const user = document.getElementById('username')!;
    const pw = document.getElementById('password')!;
    key(user, 'keydown', 'a');
    key(pw, 'keydown', 's');
    key(pw, 'keyup', 's');
    const ev = l.drain();
    expect(ev[0]).toMatchObject({ type: 'keystroke', phase: 'down', key: 'a', target: 'username' });
    expect(ev[1]).toMatchObject({ key: '*', target: 'password' });
    expect(ev[2]).toMatchObject({ key: '*', phase: 'up' });
  });

  it('records a fill without keystrokes as input with a length, not text', () => {
    const user = document.getElementById('username') as HTMLInputElement;
    user.value = 'U0001';
    user.dispatchEvent(new Event('input', { bubbles: true }));
    const ev = l.drain();
    expect(ev).toHaveLength(1);
    expect(ev[0]).toMatchObject({ type: 'input', target: 'username', length: 5 });
    expect(JSON.stringify(ev)).not.toContain('U0001');
  });

  it('does not add an input event for typed characters', () => {
    const user = document.getElementById('username') as HTMLInputElement;
    key(user, 'keydown', 'x');
    user.value = 'x';
    user.dispatchEvent(new Event('input', { bubbles: true }));
    key(user, 'keyup', 'x');
    expect(l.drain().map((e) => e.type)).toEqual(['keystroke', 'keystroke']);
  });

  it('records a later fill after typing as input', () => {
    const user = document.getElementById('username') as HTMLInputElement;
    key(user, 'keydown', 'x');
    user.dispatchEvent(new Event('input', { bubbles: true }));
    l.drain();
    user.value = 'abc';
    user.dispatchEvent(new Event('input', { bubbles: true }));
    expect(l.drain().map((e) => e.type)).toEqual(['input']);
  });

  it('records clicks by element id and stops after detach', () => {
    document.getElementById('username')!.dispatchEvent(new MouseEvent('click', { bubbles: true, clientX: 7, clientY: 9 }));
    expect(l.drain()[0]).toMatchObject({ type: 'click', target: 'username', x: 7, y: 9 });
    off();
    document.getElementById('username')!.dispatchEvent(new MouseEvent('click', { bubbles: true }));
    expect(l.size).toBe(0);
  });
});
