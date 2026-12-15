"use client";
import { useEffect, useRef, useState } from "react";
import { api, wsUrl } from "./api";
import type { LiveDecision } from "./types";

export type FeedStatus = "live" | "polling" | "reconnecting";

/** Live decisions: WebSocket push; if the socket cannot connect (proxy, firewall) fall back to polling every 3 s. */
export function useDecisionFeed(max = 25) {
  const [rows, setRows] = useState<LiveDecision[]>([]);
  const [status, setStatus] = useState<FeedStatus>("reconnecting");
  const seen = useRef(new Set<string>());

  useEffect(() => {
    let ws: WebSocket | null = null, poll: ReturnType<typeof setInterval> | null = null, closed = false, retry = 0;
    const push = (d: LiveDecision) => {
      if (seen.current.has(d.session_id)) return;
      seen.current.add(d.session_id);
      setRows((r) => [d, ...r].slice(0, max));
    };
    const startPolling = () => {
      if (poll) return;
      setStatus("polling");
      const tick = async () => {
        try {
          const list = await api.decisions(max);
          // rows from the history endpoint lack class_probs/components, so only fill an empty list from it
          setRows((cur) => cur.length ? cur : list.map((d) => ({
            session_id: d.session_id, class: d.actor_class, class_probs: {}, novel: false, trust: d.trust, fraud_p: 0,
            action: d.action, amount: d.amount, thresholds: {}, mandate_ok: d.mandate_ok, reasons: d.reasons, would_pass: [],
            components: {}, latency_ms: d.latency_ms, ts: Date.parse(d.created_at) / 1000,
          })));
          list.forEach((d) => seen.current.add(d.session_id));
        } catch { /* keep trying */ }
      };
      tick(); poll = setInterval(tick, 3000);
    };
    const connect = () => {
      if (closed) return;
      try { ws = new WebSocket(wsUrl()); } catch { startPolling(); return; }
      ws.onopen = () => { retry = 0; if (poll) { clearInterval(poll); poll = null; } setStatus("live"); };
      ws.onmessage = (e) => { try { push(JSON.parse(e.data)); } catch { /* ignore */ } };
      ws.onclose = () => {
        if (closed) return;
        if (++retry >= 2) startPolling(); else setStatus("reconnecting");
        setTimeout(connect, Math.min(10000, 1000 * 2 ** retry));
      };
    };
    // seed with history so the table is not empty on load
    api.decisions(max).then((list) => {
      list.forEach((d) => seen.current.add(d.session_id));
      setRows((cur) => cur.length ? cur : list.map((d) => ({
        session_id: d.session_id, class: d.actor_class, class_probs: {}, novel: false, trust: d.trust, fraud_p: 0,
        action: d.action, amount: d.amount, thresholds: {}, mandate_ok: d.mandate_ok, reasons: d.reasons, would_pass: [],
        components: {}, latency_ms: d.latency_ms, ts: Date.parse(d.created_at) / 1000,
      })));
    }).catch(() => {});
    connect();
    return () => { closed = true; ws?.close(); if (poll) clearInterval(poll); };
  }, [max]);

  return { rows, status };
}
