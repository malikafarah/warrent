"use client";
import { useTranslations } from "next-intl";
import { cn } from "@/lib/utils";
import type { Action } from "@/lib/types";

const STYLE: Record<Action, string> = {
  allow: "bg-allow text-white",
  step_up: "bg-step-up text-neutral-950",
  hold: "bg-hold text-white",
  block: "bg-block text-white",
};

export function ActionBadge({ action, large, className }: { action: Action; large?: boolean; className?: string }) {
  const t = useTranslations("act");
  // "badge action" classes are what bots/agents wait on in the mock bank (#decision .badge / .action)
  return (
    <span data-action={action} className={cn("badge action inline-flex items-center rounded-lg font-bold tracking-wide whitespace-nowrap",
      large ? "px-4 py-1.5 text-xl" : "px-2.5 py-0.5 text-xs", STYLE[action], className)}>
      {t(action)}
    </span>
  );
}

export const actionVar = (a: Action) => ({ allow: "var(--allow)", step_up: "var(--step-up)", hold: "var(--hold)", block: "var(--block)" })[a];
