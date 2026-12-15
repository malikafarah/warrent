"use client";
import { useTranslations } from "next-intl";

/** Semicircular Agent Trust Score gauge (0-100, higher is safer). */
export function TrustGauge({ value, size = 160 }: { value: number | null; size?: number }) {
  const t = useTranslations("bank");
  const v = value ?? 0;
  const r = 56, c = Math.PI * r;                       // half circumference
  const color = value === null ? "var(--muted-foreground)" : v >= 70 ? "var(--allow)" : v >= 40 ? "var(--step-up)" : "var(--block)";
  return (
    <div className="relative" style={{ width: size, height: size * 0.62 }} role="meter" aria-valuemin={0} aria-valuemax={100}
      aria-valuenow={value ?? undefined} aria-label={t("trust")}>
      <svg viewBox="0 0 140 84" className="size-full" aria-hidden>
        <path d="M14 70 A56 56 0 0 1 126 70" fill="none" stroke="var(--muted)" strokeWidth="12" strokeLinecap="round" />
        <path d="M14 70 A56 56 0 0 1 126 70" fill="none" stroke={color} strokeWidth="12" strokeLinecap="round"
          strokeDasharray={c} strokeDashoffset={c * (1 - v / 100)} style={{ transition: "stroke-dashoffset .5s ease, stroke .3s" }} />
      </svg>
      <div className="absolute inset-x-0 bottom-0 text-center leading-none">
        <span className="text-4xl font-extrabold tabular-nums">{value ?? "–"}</span>
        <span className="block pt-1 text-xs font-medium text-muted-foreground">{t("trust")} / 100</span>
      </div>
    </div>
  );
}
