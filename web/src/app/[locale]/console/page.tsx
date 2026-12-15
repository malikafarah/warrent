import { getTranslations, setRequestLocale } from "next-intl/server";
import { LiveFeed } from "@/components/console/live-feed";
import { Scenarios } from "@/components/console/scenarios";
import { StatsRow } from "@/components/console/stats-row";
import { SiteFooter } from "@/components/layout/site-footer";
import { SiteHeader } from "@/components/layout/site-header";

export default async function ConsolePage({ params }: PageProps<"/[locale]/console">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("console");
  return (
    <>
      <SiteHeader />
      <main id="main" className="mx-auto w-full max-w-6xl flex-1 space-y-8 px-4 py-8 sm:px-6">
        <div>
          <h1 className="text-3xl font-bold tracking-tight">{t("title")}</h1>
          <p className="mt-1 max-w-3xl text-muted-foreground">{t("subtitle")}</p>
        </div>
        <StatsRow />
        <Scenarios />
        <LiveFeed />
      </main>
      <SiteFooter />
    </>
  );
}
