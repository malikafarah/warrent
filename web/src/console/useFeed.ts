import { useEffect, useRef, useState } from 'react';
import { api } from '../lib/api';
import { connectStream, type StreamStatus } from '../lib/sse';
import type { DecisionRow } from '../lib/types';

const KEEP = 300;

export interface Feed { rows: DecisionRow[]; status: StreamStatus; loading: boolean; error: string | null; more: boolean; loadMore: () => void }

/** Recent decisions from the API, then new ones from the stream. Newest first, one row per session. */
export function useFeed(): Feed {
  const [rows, setRows] = useState<DecisionRow[]>([]);
  const [status, setStatus] = useState<StreamStatus>('connecting');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [cursor, setCursor] = useState<string | null>(null);
  const live = useRef(true);
  const add = useRef<(r: DecisionRow[]) => void>(() => {});

  useEffect(() => {
    live.current = true;
    add.current = (incoming: DecisionRow[]) =>
      setRows((cur) => {
        const ids = new Set(incoming.map((r) => r.session_id));
        const merged = [...incoming, ...cur.filter((r) => !ids.has(r.session_id))];
        merged.sort((a, b) => stamp(b) - stamp(a));
        return merged.slice(0, KEEP);
      });

    api.decisions({ limit: 100 })
      .then((r) => { if (live.current) { add.current(r.items); setCursor(r.next_cursor); setError(null); } })
      .catch((e: Error) => { if (live.current) setError(e.message); })
      .finally(() => { if (live.current) setLoading(false); });

    const stop = connectStream(
      '/api/stream',
      (f) => { if (f.event === 'decision') add.current([JSON.parse(f.data) as DecisionRow]); },
      setStatus,
    );
    return () => { live.current = false; stop(); };
  }, []);

  const loadMore = () => {
    if (!cursor) return;
    api.decisions({ limit: 100, cursor })
      .then((r) => { add.current(r.items); setCursor(r.next_cursor); })
      .catch((e: Error) => setError(e.message));
  };

  return { rows, status, loading, error, more: cursor !== null, loadMore };
}

export function stamp(r: DecisionRow): number {
  const t = r.created_at;
  const n = typeof t === 'number' ? (t < 1e12 ? t * 1000 : t) : Date.parse(t);
  return Number.isNaN(n) ? 0 : n;
}
