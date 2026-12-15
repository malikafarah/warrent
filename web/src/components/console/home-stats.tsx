"use client";
import { useQuery } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { Card, CardContent } from "@/components/ui/card";
import { api } from "@/lib/api";

export function HomeStats() {
  const t = useTranslations("home");
  const { data } = useQuery({ queryKey: ["stats"], queryFn: api.stats, refetchInterval: 5000 });
  const items = [
    [t("decisions"), String(data?.total ?? "–")],
    [t("p50"), data?.latency_p50_ms != null ? `${data.latency_p50_ms} ms` : "–"],
    [t("p95"), data?.latency_p95_ms != null ? `${data.latency_p95_ms} ms` : "–"],
    [t("withReasons"), data?.with_reasons_pct != null ? `${data.with_reasons_pct}%` : "–"],
  ];
  return (
    <section className="mx-auto max-w-6xl px-4 pb-14 sm:px-6" aria-labelledby="hs">
      <h2 id="hs" className="mb-3 text-lg font-semibold">{t("statsTitle")}</h2>
      <dl className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {items.map(([k, v]) => (
          <Card key={k} size="sm"><CardContent><dt className="text-xs font-medium text-muted-foreground">{k}</dt><dd className="text-3xl font-bold tabular-nums">{v}</dd></CardContent></Card>
        ))}
      </dl>
      <p className="mt-4 text-xs text-muted-foreground">{t("note")}</p>
    </section>
  );
}
