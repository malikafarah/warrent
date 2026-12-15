"use client";
import { useTranslations } from "next-intl";
import { Link, usePathname } from "@/i18n/navigation";
import { cn } from "@/lib/utils";
import { CurrencySwitcher, LocaleSwitcher } from "./switchers";

export function Logo() {
  return (
    <span className="inline-flex items-center gap-2.5 font-semibold tracking-tight">
      <span className="grid size-8 place-items-center rounded-lg bg-white text-primary shadow-sm" aria-hidden>
        <svg viewBox="0 0 24 24" className="size-5" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
          <path d="M12 3 4 6v5c0 4.5 3.2 8.2 8 10 4.8-1.8 8-5.5 8-10V6l-8-3Z" /><path d="m8.5 12 2.4 2.4 4.6-4.8" />
        </svg>
      </span>
      Warrant
    </span>
  );
}

export function SiteHeader({ bank = false }: { bank?: boolean }) {
  const t = useTranslations("common");
  const path = usePathname();
  const links = [
    { href: "/", label: t("navHome") },
    { href: "/console", label: t("navConsole") },
    { href: "/bank", label: t("navBank") },
  ] as const;
  return (
    <header className="bg-linear-to-r from-[oklch(0.3_0.06_185)] to-primary text-white">
      <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-x-6 gap-y-3 px-4 py-3 sm:px-6">
        <Link href="/" className="rounded-md outline-none focus-visible:ring-3 focus-visible:ring-white/60"><Logo /></Link>
        {!bank && (
          <nav aria-label="Main" className="order-3 flex w-full gap-1 sm:order-none sm:w-auto">
            {links.map((l) => (
              <Link key={l.href} href={l.href} aria-current={path === l.href ? "page" : undefined}
                className={cn("rounded-lg px-3 py-1.5 text-sm font-medium text-white/85 outline-none hover:bg-white/10 focus-visible:ring-3 focus-visible:ring-white/60",
                  path === l.href && "bg-white/15 text-white")}>{l.label}</Link>
            ))}
          </nav>
        )}
        <div className="flex items-center gap-2"><LocaleSwitcher /><CurrencySwitcher /></div>
      </div>
    </header>
  );
}
