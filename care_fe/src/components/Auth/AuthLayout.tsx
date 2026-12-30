import careConfig from "@careConfig";
import { Globe } from "lucide-react";
import { ReactNode, useEffect, useId } from "react";
import { useTranslation } from "react-i18next";

import { cn } from "@/lib/utils";

import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Separator } from "@/components/ui/separator";

import { AuthPanel } from "@/components/Auth/AuthPanel";

import { keysOf } from "@/Utils/utils";
import { LANGUAGES } from "@/i18n";

const availableLocales = keysOf(LANGUAGES).filter((locale) =>
  careConfig.availableLocales.includes(locale),
);

// REACT_MAIN_LOGO falls back to the stock Care logo, so only a different
// source counts as the instance's own logo. When set, it replaces the Care
// logotype at the top (upstream is credited on /licenses); instance
// logos are often square emblems, so they get more height than the wordmark.
const { hospital, mainLogo } = careConfig;
const hasInstanceLogo = [mainLogo?.dark, mainLogo?.light].some(
  (source) => source && source !== "/images/care_logo.svg",
);
const brandLogo = hasInstanceLogo
  ? {
      onLight: mainLogo?.dark ?? mainLogo?.light,
      onDark: mainLogo?.light ?? mainLogo?.dark,
      className: "h-16 w-auto md:h-20 max-w-56 shrink-0 object-contain",
    }
  : {
      onLight: "/images/care_logo_on_light.svg",
      onDark: "/images/care_logo_on_dark.svg",
      className: "h-auto w-36",
    };

const deploymentLogos = [careConfig.stateLogo, careConfig.customLogo].filter(
  (logo) => logo?.light || logo?.dark,
);

function LanguageSelect() {
  const { t, i18n } = useTranslation();
  const labelId = useId();

  // Screen readers pick pronunciation from <html lang>, which index.html
  // hard-codes to "en"; keep it in step with a saved or chosen language.
  useEffect(() => {
    document.documentElement.setAttribute("lang", i18n.language);
  }, [i18n.language]);

  if (availableLocales.length < 2) return null;

  const current =
    availableLocales.find(
      (locale) =>
        i18n.language === locale || i18n.language.startsWith(`${locale}-`),
    ) ?? availableLocales[0];

  const changeLanguage = (locale: string) => {
    i18n.changeLanguage(locale);
    localStorage.setItem("i18nextLng", locale);
  };

  return (
    <div className="w-36 shrink-0">
      <span id={labelId} className="sr-only">
        {t("language")}
      </span>
      <Select value={current} onValueChange={changeLanguage}>
        <SelectTrigger aria-labelledby={labelId} className="w-full">
          <Globe aria-hidden="true" className="size-4" strokeWidth={1.5} />
          <SelectValue />
        </SelectTrigger>
        <SelectContent alignItemWithTrigger={false}>
          {availableLocales.map((locale) => (
            <SelectItem key={locale} value={locale} lang={locale}>
              {LANGUAGES[locale]}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    </div>
  );
}

/**
 * Full-page frame shared by the public auth screens (login, 2FA, password
 * reset), following the careui staff-sign-in-01 block. Mobile scrolls as a
 * document so the keyboard cannot pin the logo strip above the form.
 */
export function AuthLayout({ children }: { children: ReactNode }) {
  const { t } = useTranslation();
  const customDescriptionHtml = __CUSTOM_DESCRIPTION_HTML__;

  return (
    <div className="flex min-h-svh flex-col bg-background lg:h-dvh lg:min-h-0 lg:flex-row lg:overflow-hidden">
      <main className="relative flex min-w-0 flex-1 flex-col items-center gap-4 p-5 lg:min-h-0 lg:overflow-x-hidden lg:overflow-y-auto lg:px-10 lg:py-5">
        <div className="flex w-full max-w-md flex-1 flex-col gap-4">
          <div className="flex min-w-0 items-center gap-4">
            {deploymentLogos.map((logo, index) => (
              <div key={index} className="flex items-center">
                <img
                  src={logo?.dark ?? logo?.light}
                  alt={t("state_logo")}
                  className="h-10 w-auto dark:hidden"
                />
                <img
                  src={logo?.light ?? logo?.dark}
                  alt={t("state_logo")}
                  className="hidden h-10 w-auto dark:block"
                />
              </div>
            ))}
            {deploymentLogos.length > 0 && (
              <Separator
                orientation="vertical"
                aria-hidden="true"
                className="h-8"
              />
            )}
            <img
              src={brandLogo.onLight}
              alt={hospital.name ? "" : t("care")}
              className={cn(brandLogo.className, "dark:hidden")}
            />
            <img
              src={brandLogo.onDark}
              alt={hospital.name ? "" : t("care")}
              className={cn(brandLogo.className, "hidden dark:block")}
            />
            {hospital.name && (
              <p className="min-w-0 [font-family:var(--font-heading)]">
                <span
                  className={cn(
                    "block font-bold text-balance text-primary",
                    hospital.name.length > 16
                      ? "text-xl leading-7 md:text-2xl md:leading-8"
                      : "text-3xl leading-9 tracking-tight md:text-4xl md:leading-11",
                  )}
                >
                  {hospital.name}
                </span>
                {hospital.kind && (
                  <span className="block text-lg leading-6 font-semibold">
                    {hospital.kind}
                  </span>
                )}
                {hospital.city && (
                  <span className="block text-base text-muted-foreground">
                    {hospital.city}
                  </span>
                )}
              </p>
            )}
          </div>
          <div className="w-full lg:my-auto">{children}</div>
        </div>
        <footer className="z-10 bg-background py-2 lg:sticky lg:bottom-0 flex w-full max-w-md flex-col items-center gap-2 text-center text-sm leading-6 text-muted-foreground">
          {customDescriptionHtml && (
            <div dangerouslySetInnerHTML={{ __html: customDescriptionHtml }} />
          )}
          <LanguageSelect />
        </footer>
      </main>
      <AuthPanel />
    </div>
  );
}
