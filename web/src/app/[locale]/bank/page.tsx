import { setRequestLocale } from "next-intl/server";
import { BankApp } from "@/components/bank/bank-app";
import { SiteHeader } from "@/components/layout/site-header";

export default async function BankPage({ params }: PageProps<"/[locale]/bank">) {
  const { locale } = await params;
  setRequestLocale(locale);
  return (
    <>
      <SiteHeader />
      <main id="main" className="flex-1"><BankApp /></main>
    </>
  );
}
