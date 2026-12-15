"use client";
import { useTranslations } from "next-intl";
import { useCurrency } from "./currency";

/**
 * "R07 payee ATK-1 not in mandate" -> localised text for R07, keeping concrete values (payee id, merchant category, amount).
 * Unknown codes fall back to the English the API sent.
 */
export function useReasonText() {
  const t = useTranslations("reasons");
  const { money } = useCurrency();
  return (raw: string): string => {
    const m = /^(R\d{2})\s*(.*)$/.exec(raw);
    if (!m || !t.has(m[1] as never)) return raw;
    const [, code, rest] = m;
    const detail: string[] = [];
    if (code === "R07" || code === "R08") {
      const v = /(?:payee|merchant category)\s+(\S+)/.exec(rest);
      if (v) detail.push(v[1]);
    }
    if (code === "R06") {
      const a = /₹([\d,]+)/.exec(rest);
      if (a) detail.push(money(Number(a[1].replace(/,/g, ""))));
    }
    return `${code} · ${t(code as never)}${detail.length ? ` (${detail.join(", ")})` : ""}`;
  };
}
