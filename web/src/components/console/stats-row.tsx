"use client";
import { useQuery } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { Card, CardContent } from "@/components/ui/card";
import { api } from "@/lib/api";
import { actionVar } from "@/components/common/action-badge";
import type { Action } from "@/lib/types";

function Stat({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <Card size="sm"><CardContent className="space-y-1">
      <p className="text-xs font-medium text-muted-foreground">{label}</p>
      <p className="text-2xl font-bold tabular-nums">{value}</p>
      {hint && <p className="text-xs text-muted-foreground">{hint}</p>}
    </CardContent></Card>
  );
}

function Mix({ title, data, color, label }: { title: string; data: Record<string, number>; color: (k: string) => string; label: (k: string) => string }) {
  const total = Object.values(data).reduce((a, b) => a + b, 0);
  return (
    <Card size="sm"><CardContent className="space-y-2">
      <p className="text-xs font-medium text-muted-foreground">{title}</p>
      <div className="flex h-2.5 overflow-hidden rounded-full bg-muted" role="img" aria-label={title}>
        {Object.entries(data).map(([k, n]) => <span key={k} style={{ width: `${(100 * n) / (total || 1)}%`, background: color(k) }} />)}
      </div>
      <ul className="flex flex-wrap gap-x-3 gap-y-1 text-xs">
        {Object.entries(data).map(([k, n]) => (
          <li key={k} className="inline-flex items-center gap-1.5"><span className="size-2 rounded-full" style={{ background: color(k) }} />{label(k)} <b className="tabular-nums">{n}</b></li>
        ))}
        {total === 0 && <li className="text-muted-foreground">–</li>}
      </ul>
    </CardContent></Card>
  );
}

const CLASS_COLOR: Record<string, string> = { human: "oklch(0.55 0.1 182)", bot: "oklch(0.6 0.12 260)", agent: "oklch(0.62 0.15 310)", unknown_automation: "oklch(0.6 0.02 200)" };

export function StatsRow() {
  const t = useTranslations("console");
  const tc = useTranslations();
  const { data } = useQuery({ queryKey: ["stats"], queryFn: api.stats, refetchInterval: 4000 });
  const ms = (v: number | null | undefined) => (v == null ? "–" : `${v} ms`);
  return (
    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-6">
      <Stat label={t("statsTotal")} value={String(data?.total ?? 0)} />
      <Stat label={t("statsP50")} value={ms(data?.latency_p50_ms)} hint="< 100 ms" />
      <Stat label={t("statsP95")} value={ms(data?.latency_p95_ms)} hint="< 100 ms" />
      <Stat label={t("statsReasons")} value={data?.with_reasons_pct == null ? "–" : `${data.with_reasons_pct}%`} hint="100%" />
      <div className="lg:col-span-1"><Mix title={t("actionMix")} data={data?.by_action ?? {}} color={(k) => actionVar(k as Action)} label={(k) => tc(`act.${k}` as never)} /></div>
      <div className="lg:col-span-1"><Mix title={t("classMix")} data={data?.by_class ?? {}} color={(k) => CLASS_COLOR[k] ?? "gray"} label={(k) => tc(`cls.${k}` as never)} /></div>
    </div>
  );
}
