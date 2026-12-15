"use client";
import { useQuery } from "@tanstack/react-query";
import { Play, Loader2 } from "lucide-react";
import { useTranslations } from "next-intl";
import { useRef, useState } from "react";
import { DecisionBody } from "@/components/common/decision-card";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { api } from "@/lib/api";
import type { ScoreResult } from "@/lib/types";

const NOW = 1.75e9 + 3600; // demo sessions carry mandates issued at this synthetic time
const KEYS = ["human", "honest_agent", "hijacked_agent"] as const;
const LABEL = { human: ["scHuman", "scHumanSub"], honest_agent: ["scHonest", "scHonestSub"], hijacked_agent: ["scHijack", "scHijackSub"] } as const;
type Key = (typeof KEYS)[number];
type Frame = { r: ScoreResult; n: number; total: number };

export function Scenarios() {
  const t = useTranslations("console");
  const { data: demos } = useQuery({ queryKey: ["demo"], queryFn: api.demoSessions, staleTime: Infinity });
  const [frames, setFrames] = useState<Partial<Record<Key, Frame>>>({});
  const [running, setRunning] = useState(false);
  const runId = useRef(0);

  async function replay() {
    if (!demos) return;
    const id = ++runId.current;
    setRunning(true); setFrames({});
    await Promise.all(KEYS.map(async (k) => {
      const s = demos[k]; if (!s) return;
      const total = s.events.length, steps = 12;
      for (let i = 1; i <= steps; i++) {
        if (runId.current !== id) return;
        const n = Math.max(1, Math.round((total * i) / steps));
        const r = await api.score({ ...s, events: s.events.slice(0, n) }, NOW);   // the session so far: scored as events arrive
        if (runId.current !== id) return;
        setFrames((f) => ({ ...f, [k]: { r, n, total } }));
        await new Promise((ok) => setTimeout(ok, 450));
      }
    }));
    if (runId.current === id) setRunning(false);
  }

  return (
    <section aria-labelledby="sc-h" className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 id="sc-h" className="text-lg font-semibold">{t("scenariosH")}</h2>
        <Button onClick={replay} disabled={!demos || running}>
          {running ? <Loader2 className="animate-spin" /> : <Play />}{running ? t("running") : t("replay")}
        </Button>
      </div>
      <div className="grid gap-4 md:grid-cols-3">
        {KEYS.map((k) => {
          const f = frames[k];
          return (
            <Card key={k}>
              <CardHeader>
                <CardTitle>{t(LABEL[k][0])}</CardTitle>
                <CardDescription>{f ? `${f.n} / ${f.total} ${t("events")}` : t(LABEL[k][1])}</CardDescription>
              </CardHeader>
              <CardContent>{f ? <DecisionBody r={f.r} detailed /> : <div className="grid h-40 place-items-center text-sm text-muted-foreground">–</div>}</CardContent>
            </Card>
          );
        })}
      </div>
    </section>
  );
}
