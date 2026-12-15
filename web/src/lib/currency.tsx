"use client";
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

/** Scoring always runs in INR (the cost matrix is in rupees). Other currencies are a display layer at fixed DEMO rates. */
export const CURRENCIES = {
  INR: { rate: 1, locale: "en-IN", label: "₹ INR" },
  USD: { rate: 84, locale: "en-US", label: "$ USD" },
  EUR: { rate: 91, locale: "de-DE", label: "€ EUR" },
  GBP: { rate: 107, locale: "en-GB", label: "£ GBP" },
  AED: { rate: 22.9, locale: "ar-AE", label: "د.إ AED" },
  SGD: { rate: 63, locale: "en-SG", label: "S$ SGD" },
} as const;
export type CurrencyCode = keyof typeof CURRENCIES;

interface Ctx {
  cur: CurrencyCode;
  setCur: (c: CurrencyCode) => void;
  /** format an INR amount in the selected currency */
  money: (inr: number, as?: CurrencyCode) => string;
  /** convert a value typed in the selected currency to INR */
  toInr: (v: number) => number;
}
const CurrencyCtx = createContext<Ctx | null>(null);

export function CurrencyProvider({ children }: { children: ReactNode }) {
  const [cur, setCurState] = useState<CurrencyCode>("INR");
  useEffect(() => {
    const saved = localStorage.getItem("w_cur") as CurrencyCode | null;
    if (saved && saved in CURRENCIES) setCurState(saved);
  }, []);
  const setCur = useCallback((c: CurrencyCode) => { setCurState(c); localStorage.setItem("w_cur", c); }, []);
  const value = useMemo<Ctx>(() => ({
    cur, setCur,
    money: (inr, as = cur) => {
      const c = CURRENCIES[as];
      return new Intl.NumberFormat(c.locale, { style: "currency", currency: as, maximumFractionDigits: as === "INR" ? 0 : 2 }).format(inr / c.rate);
    },
    toInr: (v) => v * CURRENCIES[cur].rate,
  }), [cur, setCur]);
  return <CurrencyCtx.Provider value={value}>{children}</CurrencyCtx.Provider>;
}

export function useCurrency(): Ctx {
  const c = useContext(CurrencyCtx);
  if (!c) throw new Error("useCurrency outside CurrencyProvider");
  return c;
}
