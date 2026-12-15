import { defineRouting } from "next-intl/routing";

export const locales = ["en", "hi", "es", "ar"] as const;
export type Locale = (typeof locales)[number];
export const rtlLocales: Locale[] = ["ar"];

export const routing = defineRouting({
  locales,
  defaultLocale: "en",
  localePrefix: "as-needed", // /bank stays /bank for English, so bots and agents keep one stable URL
});
