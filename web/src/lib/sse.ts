// Fetch-based server-sent events with a stall watchdog and jittered backoff.
// The approach follows Paylock apps/web/src/lib/events.tsx (Apache-2.0).
export interface SseFrame { event: string; data: string }

/** Splits a text buffer into complete frames and the unfinished rest. */
export function parseFrames(buf: string): { frames: SseFrame[]; rest: string } {
  const text = buf.replace(/\r\n?/g, '\n');
  const parts = text.split('\n\n');
  const rest = parts.pop() ?? '';
  const frames: SseFrame[] = [];
  for (const part of parts) {
    let event = 'message';
    const data: string[] = [];
    for (const line of part.split('\n')) {
      if (!line || line.startsWith(':')) continue;
      const i = line.indexOf(':');
      const field = i < 0 ? line : line.slice(0, i);
      const value = i < 0 ? '' : line.slice(i + 1).replace(/^ /, '');
      if (field === 'event') event = value;
      else if (field === 'data') data.push(value);
    }
    if (data.length) frames.push({ event, data: data.join('\n') });
  }
  return { frames, rest };
}

export type StreamStatus = 'connecting' | 'live' | 'down';

export function connectStream(
  url: string,
  onFrame: (f: SseFrame) => void,
  onStatus: (s: StreamStatus) => void,
  opts: { stallMs?: number; minBackoff?: number; maxBackoff?: number } = {},
): () => void {
  const { stallMs = 60_000, minBackoff = 1000, maxBackoff = 15_000 } = opts;
  let stop = false;
  let backoff = minBackoff;
  let ctl: AbortController | undefined;
  let timer: ReturnType<typeof setTimeout> | undefined;

  const run = async () => {
    ctl = new AbortController();
    let dog: ReturnType<typeof setTimeout> | undefined;
    const arm = () => { clearTimeout(dog); dog = setTimeout(() => ctl?.abort(), stallMs); };
    try {
      arm();
      const res = await fetch(url, { signal: ctl.signal, headers: { accept: 'text/event-stream' } });
      if (!res.ok || !res.body) throw new Error(`stream ${res.status}`);
      onStatus('live');
      backoff = minBackoff;
      const reader = res.body.getReader();
      const dec = new TextDecoder();
      let buf = '';
      for (;;) {
        const { done, value } = await reader.read();
        if (done) break;
        arm();
        const out = parseFrames(buf + dec.decode(value, { stream: true }));
        buf = out.rest;
        for (const f of out.frames) { try { onFrame(f); } catch (e) { console.error(e); } }
      }
    } catch { /* retry below */ } finally { clearTimeout(dog); }
    if (stop) return;
    onStatus('down');
    const wait = backoff * (0.7 + Math.random() * 0.6);
    backoff = Math.min(backoff * 2, maxBackoff);
    timer = setTimeout(() => { if (!stop) { onStatus('connecting'); void run(); } }, wait);
  };

  onStatus('connecting');
  void run();
  return () => { stop = true; clearTimeout(timer); ctl?.abort(); };
}
