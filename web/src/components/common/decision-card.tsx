"use client";
import { ShieldAlert, ShieldCheck, ShieldQuestion } from "lucide-react";
import { useTranslations } from "next-intl";
import { useCurrency } from "@/lib/currency";
import { useReasonText } from "@/lib/reasons";
import type { LiveDecision, ScoreResult } from "@/lib/types";
import { cn } from "@/lib/utils";
import { ActionBadge } from "./action-badge";
import { ComponentChart } from "./component-chart";
import { TrustGauge } from "./trust-gauge";

export function MandateChip({ ok }: { ok: boolean | null }) {
  const t = useTranslations("bank");
  const [Icon, label, cls] = ok === null ? [ShieldQuestion, t("mandateNone"), "text-muted-foreground border-border"]
    : ok ? [ShieldCheck, t("mandateOk"), "text-allow border-allow/50 bg-allow/5"] : [ShieldAlert, t("mandateBad"), "text-block border-block/50 bg-block/5"];
  return (
    <span className={cn("inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-semibold", cls)}>
      <Icon className="size-3.5" aria-hidden />{t("mandateH")}: {label}
    </span>
  );
}

export function ClassBars({ probs }: { probs: Record<string, number> }) {
  const t = useTranslations("cls");
  return (
    <div className="space-y-1.5" aria-hidden>
      {Object.entries(probs).map(([k, v]) => (
        <div key={k} className="grid grid-cols-[6.5rem_1fr_2.5rem] items-center gap-2 text-xs">
          <span className="truncate text-muted-foreground">{t(k as never)}</span>
          <span className="h-1.5 overflow-hidden rounded-full bg-muted"><span className="block h-full rounded-full bg-primary transition-[width] duration-500" style={{ width: `${v * 100}%` }} /></span>
          <span className="text-end tabular-nums">{Math.round(v * 100)}%</span>
        </div>
      ))}
    </div>
  );
}

/** One scored decision: trust gauge, action, who acted, mandate status, ranked reasons, what would pass. */
export function DecisionBody({ r, detailed }: { r: ScoreResult | LiveDecision; detailed?: boolean }) {
  const t = useTranslations();
  const reason = useReasonText();
  const { money } = useCurrency();
  return (
    <div className="space-y-4">
      <div className="flex items-end justify-between gap-3">
        <TrustGauge value={r.trust} />
        <div className="space-y-2 text-end">
          <ActionBadge action={r.action} large />
          <p className="text-xs text-muted-foreground">{t(`actNote.${r.action}`)}</p>
        </div>
      </div>
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <span className="rounded-md bg-muted px-2 py-0.5 text-xs font-semibold">{t(`cls.${r.class}`)}</span>
        <span className="text-muted-foreground tabular-nums">{money(r.amount)} · {r.latency_ms} ms</span>
        <MandateChip ok={r.mandate_ok} />
      </div>
      {detailed && Object.keys(r.class_probs).length > 0 && <ClassBars probs={r.class_probs} />}
      <div>
        <p className="mb-1 text-xs font-semibold">{t("bank.reasons")}</p>
        <ol className="list-decimal space-y-1 ps-5 text-sm marker:text-muted-foreground">
          {r.reasons.map((x, i) => <li key={i}>{reason(x)}</li>)}
        </ol>
      </div>
      {r.would_pass.length > 0 && (
        <div className="rounded-lg bg-muted/70 p-3 text-sm">
          <p className="mb-1 text-xs font-semibold">{t("bank.wouldPass")}</p>
          <ul className="list-disc space-y-0.5 ps-5 text-muted-foreground">{r.would_pass.map((x, i) => <li key={i}>{x}</li>)}</ul>
        </div>
      )}
      {detailed && <ComponentChart components={r.components} />}
    </div>
  );
}
