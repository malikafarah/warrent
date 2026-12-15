"use client";
import { useTranslations } from "next-intl";
import { Bar, BarChart, Cell, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

/** "What moved the trust score": the SHAP contributions grouped into components. Positive adds trust. */
export function ComponentChart({ components }: { components: Record<string, number> }) {
  const t = useTranslations("console");
  const data = Object.entries(components).map(([name, v]) => ({ name, v })).sort((a, b) => b.v - a.v);
  if (!data.length) return null;
  return (
    <div>
      <p className="mb-1 text-xs font-semibold">{t("components")}</p>
      <p className="mb-2 text-xs text-muted-foreground">{t("components_hint")}</p>
      <div className="h-40" dir="ltr">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} layout="vertical" margin={{ left: 8, right: 16, top: 4, bottom: 4 }}>
            <XAxis type="number" hide domain={["auto", "auto"]} />
            <YAxis type="category" dataKey="name" width={86} tick={{ fontSize: 11 }} axisLine={false} tickLine={false} />
            <ReferenceLine x={0} stroke="var(--border)" />
            <Tooltip cursor={{ fill: "var(--muted)" }} formatter={(v) => (typeof v === "number" ? v.toFixed(2) : v)} />
            <Bar dataKey="v" radius={3} barSize={14} isAnimationActive={false}>
              {data.map((d) => <Cell key={d.name} fill={d.v >= 0 ? "var(--allow)" : "var(--block)"} />)}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
