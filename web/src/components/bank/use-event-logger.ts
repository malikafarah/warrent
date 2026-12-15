"use client";
import { useCallback, useEffect, useRef } from "react";
import { api } from "@/lib/api";

type Ev = { t: number; type: string; [k: string]: unknown };

declare global {
  interface Window { sid: string | null }
}

/**
 * Behavioural event logger for the mock bank: every click, key timing, paste, programmatic fill and
 * throttled mouse move, with times in seconds since page load. This is the raw signal Warrant turns into features.
 * Event names and semantics match the dataset the models were trained on (see warrant/schema.py).
 */
export function useEventLogger() {
  const buf = useRef<Ev[]>([]);
  const t0 = useRef(0);
  const sid = useRef<string | null>(null);

  const log = useCallback((e: Omit<Ev, "t">) => {
    buf.current.push({ t: +((performance.now() - t0.current) / 1000).toFixed(4), ...e } as Ev);
  }, []);

  useEffect(() => {
    t0.current = performance.now();
    window.sid = null;                        // bots and agents read this global to find their session
    let lastMove = 0, lastKey = 0;
    const field = (e: Event) => (e.target as HTMLInputElement | null);
    const onMove = (e: MouseEvent) => { const t = performance.now(); if (t - lastMove < 16) return; lastMove = t; log({ type: "mousemove", x: e.clientX, y: e.clientY }); };
    const onClick = (e: MouseEvent) => {
      const tgt = (e.target as Element).closest("[id],[data-go]") as HTMLElement | null;
      log({ type: "click", x: e.clientX, y: e.clientY, target: tgt ? (tgt.id || tgt.dataset.go || "") : "" });
    };
    const onKeyDown = (e: KeyboardEvent) => { lastKey = performance.now(); log({ type: "keydown", key: field(e)?.type === "password" ? "•" : e.key, field: field(e)?.id }); };
    const onKeyUp = (e: KeyboardEvent) => log({ type: "keyup", key: field(e)?.type === "password" ? "•" : e.key, field: field(e)?.id });
    const onPaste = (e: ClipboardEvent) => log({ type: "paste", field: field(e)?.id, value_len: (e.clipboardData?.getData("text") ?? "").length });
    // a value set without key presses (programmatic fill) is an input event with no keydown just before it
    const onInput = (e: Event) => { if (performance.now() - lastKey > 50) log({ type: "input", field: field(e)?.id, value_len: (field(e)?.value ?? "").length }); };

    window.addEventListener("mousemove", onMove, { passive: true });
    window.addEventListener("click", onClick, true);
    window.addEventListener("keydown", onKeyDown, true);
    window.addEventListener("keyup", onKeyUp, true);
    window.addEventListener("paste", onPaste, true);
    window.addEventListener("input", onInput, true);
    log({ type: "page", path: "/login" });

    const timer = setInterval(() => {
      if (!sid.current || !buf.current.length) return;
      const events = buf.current; buf.current = [];
      api.bank.events(sid.current, events).catch(() => { buf.current = [...events, ...buf.current]; });
    }, 2000);
    return () => {
      clearInterval(timer);
      window.removeEventListener("mousemove", onMove); window.removeEventListener("click", onClick, true);
      window.removeEventListener("keydown", onKeyDown, true); window.removeEventListener("keyup", onKeyUp, true);
      window.removeEventListener("paste", onPaste, true); window.removeEventListener("input", onInput, true);
    };
  }, [log]);

  return {
    log,
    setSession: (id: string) => { sid.current = id; window.sid = id; },
    drain: () => { const e = buf.current; buf.current = []; return e; },
  };
}

export function fingerprint() {
  const m = navigator.userAgent.match(/(HeadlessChrome|Edg|Chrome|Firefox|Version)\/(\d+)/);
  return {
    ua: m ? (m[1] === "Version" ? "Safari" : m[1]) + "/" + m[2] : "other",
    webdriver: !!navigator.webdriver, screen: [screen.width, screen.height],
    tz: Intl.DateTimeFormat().resolvedOptions().timeZone, plugins: navigator.plugins.length,
    languages: (navigator.languages || []).length, touch: "ontouchstart" in window,
  };
}
