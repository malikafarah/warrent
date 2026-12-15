"use client";
import { Globe, Coins } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useTransition } from "react";
import { usePathname, useRouter } from "@/i18n/navigation";
import { locales, type Locale } from "@/i18n/routing";
import { CURRENCIES, useCurrency, type CurrencyCode } from "@/lib/currency";
import { cn } from "@/lib/utils";

const LANG_NAMES: Record<Locale, string> = { en: "English", hi: "हिन्दी", es: "Español", ar: "العربية" };

const selectCls = "h-9 appearance-none rounded-lg border border-white/25 bg-white/10 ps-8 pe-3 text-sm text-white outline-none " +
  "hover:bg-white/15 focus-visible:ring-3 focus-visible:ring-white/50 [&>option]:text-neutral-900";

function Field({ icon, children, className }: { icon: React.ReactNode; children: React.ReactNode; className?: string }) {
  return (
    <span className={cn("relative inline-flex items-center", className)}>
      <span className="pointer-events-none absolute start-2.5 text-white/80">{icon}</span>
      {children}
    </span>
  );
}

export function LocaleSwitcher() {
  const t = useTranslations("common");
  const locale = useLocale() as Locale;
  const pathname = usePathname();
  const router = useRouter();
  const [pending, start] = useTransition();
  return (
    <Field icon={<Globe className="size-4" aria-hidden />}>
      <select aria-label={t("language")} className={selectCls} value={locale} disabled={pending}
        onChange={(e) => start(() => router.replace(pathname, { locale: e.target.value as Locale }))}>
        {locales.map((l) => <option key={l} value={l}>{LANG_NAMES[l]}</option>)}
      </select>
    </Field>
  );
}

export function CurrencySwitcher() {
  const t = useTranslations("common");
  const { cur, setCur } = useCurrency();
  return (
    <Field icon={<Coins className="size-4" aria-hidden />}>
      <select aria-label={t("currency")} className={selectCls} value={cur} onChange={(e) => setCur(e.target.value as CurrencyCode)}>
        {Object.entries(CURRENCIES).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
      </select>
    </Field>
  );
}
