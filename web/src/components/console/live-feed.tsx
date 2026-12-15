"use client";
import { Radio, X } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";
import { ActionBadge } from "@/components/common/action-badge";
import { DecisionBody } from "@/components/common/decision-card";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useCurrency } from "@/lib/currency";
import { useReasonText } from "@/lib/reasons";
import { useDecisionFeed } from "@/lib/use-decision-feed";
import { cn } from "@/lib/utils";

export function LiveFeed() {
  const t = useTranslations();
  const reason = useReasonText();
  const { money } = useCurrency();
  const { rows, status } = useDecisionFeed(25);
  const [sel, setSel] = useState<string | null>(null);
  const picked = rows.find((r) => r.session_id === sel);
  const dot = status === "live" ? "bg-allow" : status === "polling" ? "bg-step-up" : "bg-muted-foreground";

  return (
    <section aria-labelledby="feed-h" className={cn("grid gap-4", picked && "lg:grid-cols-[1fr_24rem]")}>
      <Card>
        <CardHeader>
          <CardTitle id="feed-h">{t("console.feedH")}</CardTitle>
          <CardDescription>{t("console.feedSub")}</CardDescription>
          <span className="inline-flex items-center gap-1.5 text-xs font-medium text-muted-foreground" role="status">
            <span className={cn("size-2 rounded-full", dot, status === "live" && "animate-pulse")} /><Radio className="size-3.5" aria-hidden />
            {status === "live" ? t("common.live") : status === "polling" ? t("common.polling") : t("common.reconnecting")}
          </span>
        </CardHeader>
        <CardContent>
          <Table>
            <TableHeader><TableRow>
              <TableHead>{t("console.session")}</TableHead><TableHead>{t("console.cClass")}</TableHead><TableHead>{t("console.cTrust")}</TableHead>
              <TableHead>{t("console.cAction")}</TableHead><TableHead>{t("console.cAmount")}</TableHead><TableHead className="hidden xl:table-cell">{t("console.cTop")}</TableHead>
            </TableRow></TableHeader>
            <TableBody>
              {rows.length === 0 && <TableRow><TableCell colSpan={6} className="py-8 text-center text-muted-foreground">{t("console.empty")}</TableCell></TableRow>}
              {rows.map((r) => (
                <TableRow key={r.session_id} tabIndex={0} data-state={sel === r.session_id ? "selected" : undefined} className="cursor-pointer"
                  onClick={() => setSel(r.session_id)} onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && setSel(r.session_id)}>
                  <TableCell className="font-mono text-xs">{r.session_id}</TableCell>
                  <TableCell>{t(`cls.${r.class}`)}</TableCell>
                  <TableCell className="tabular-nums font-semibold">{r.trust}</TableCell>
                  <TableCell><ActionBadge action={r.action} /></TableCell>
                  <TableCell className="tabular-nums">{money(r.amount)}</TableCell>
                  <TableCell className="hidden max-w-xs truncate text-muted-foreground xl:table-cell">{r.reasons.slice(0, 2).map(reason).join("; ")}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>

      {picked && (
        <Card className="h-fit lg:sticky lg:top-4">
          <CardHeader>
            <CardTitle>{t("console.detailH")}</CardTitle>
            <CardDescription className="font-mono">{picked.session_id}</CardDescription>
            <Button variant="ghost" size="icon" className="absolute end-3 top-3" onClick={() => setSel(null)} aria-label={t("console.close")}><X /></Button>
          </CardHeader>
          <CardContent><DecisionBody r={picked} detailed /></CardContent>
        </Card>
      )}
    </section>
  );
}
