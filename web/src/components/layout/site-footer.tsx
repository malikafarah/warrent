import { useTranslations } from "next-intl";

export function SiteFooter() {
  const t = useTranslations("common");
  return (
    <footer className="border-t bg-card">
      <div className="mx-auto max-w-6xl px-4 py-5 text-xs text-muted-foreground sm:px-6">{t("footer")}</div>
    </footer>
  );
}
