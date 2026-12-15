import { Activity, ArrowRight, Fingerprint, Landmark, ScrollText, ShieldCheck } from "lucide-react";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { HomeStats } from "@/components/console/home-stats";
import { SiteFooter } from "@/components/layout/site-footer";
import { SiteHeader } from "@/components/layout/site-header";
import { buttonVariants } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Link } from "@/i18n/navigation";
import { cn } from "@/lib/utils";

export default async function HomePage({ params }: PageProps<"/[locale]">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("home");
  const steps = [
    { icon: Fingerprint, t: t("s1t"), d: t("s1d") },
    { icon: Activity, t: t("s2t"), d: t("s2d") },
    { icon: ScrollText, t: t("s3t"), d: t("s3d") },
    { icon: ShieldCheck, t: t("s4t"), d: t("s4d") },
  ];
  return (
    <>
      <SiteHeader />
      <main id="main" className="flex-1">
        <section className="bg-linear-to-b from-primary/10 to-transparent">
          <div className="mx-auto max-w-6xl px-4 pb-14 pt-14 sm:px-6 sm:pt-20">
            <p className="mb-4 inline-flex rounded-full border border-primary/25 bg-card px-3 py-1 text-xs font-semibold text-primary">{t("eyebrow")}</p>
            <h1 className="max-w-3xl text-4xl font-extrabold leading-[1.1] tracking-tight text-balance sm:text-6xl">{t("title")}</h1>
            <p className="mt-5 max-w-2xl text-lg text-muted-foreground text-pretty">{t("subtitle")}</p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Link href="/console" className={cn(buttonVariants({ size: "lg" }), "h-11 px-5 text-base")}>{t("ctaConsole")}<ArrowRight className="rtl:rotate-180" /></Link>
              <Link href="/bank" className={cn(buttonVariants({ size: "lg", variant: "outline" }), "h-11 px-5 text-base")}><Landmark />{t("ctaBank")}</Link>
            </div>
          </div>
        </section>
        <section className="mx-auto max-w-6xl px-4 pb-12 sm:px-6">
          <ol className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {steps.map((s, i) => (
              <li key={i}><Card className="h-full"><CardContent className="space-y-2">
                <span className="grid size-10 place-items-center rounded-lg bg-primary/10 text-primary"><s.icon className="size-5" aria-hidden /></span>
                <h2 className="font-semibold"><span className="text-muted-foreground tabular-nums">{i + 1}. </span>{s.t}</h2>
                <p className="text-sm text-muted-foreground">{s.d}</p>
              </CardContent></Card></li>
            ))}
          </ol>
        </section>
        <HomeStats />
      </main>
      <SiteFooter />
    </>
  );
}
