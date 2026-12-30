import { useTranslation } from "react-i18next";

import { useIsOff } from "@/features";

/** One sentence a line, so no language breaks in the middle of one. */
function Sentences({ text }: { text: string }) {
  return text.split(/(?<=[.।]) /).map((sentence) => (
    <span key={sentence} className="block">
      {sentence}{" "}
    </span>
  ));
}

/** The hospital photo beside the sign-in form, or above it on phones and tablets. */
export function AuthPanel() {
  const { t } = useTranslation();
  const beds = !useIsOff()("beds");
  return (
    <aside className="relative order-first h-44 shrink-0 overflow-hidden bg-[#0c4847] text-white max-lg:[@media(max-height:560px)]:hidden md:h-72 lg:order-last lg:h-auto lg:w-[56%]">
      {/* Made with AI: these people do not exist. See docs/LOOK.md. */}
      <img
        src="/images/login-hospital.jpg"
        alt=""
        className="absolute inset-0 size-full object-cover object-[50%_24%] md:object-[50%_18%] lg:object-[50%_18%]"
      />
      <div className="absolute inset-0 hidden bg-linear-to-t from-[#062b2a] via-[#062b2a]/80 via-35% to-transparent to-65% lg:block" />
      <div className="absolute inset-x-0 bottom-0 hidden p-12 lg:block">
        <p className="max-w-2xl [font-family:var(--font-heading)] text-4xl leading-13 font-bold text-balance xl:text-5xl xl:leading-16">
          <Sentences
            text={t(beds ? "auth_panel_title" : "auth_panel_title_clinic")}
          />
        </p>
        <p className="mt-4 max-w-xl text-xl leading-8 text-pretty">
          <Sentences
            text={t(beds ? "auth_panel_text" : "auth_panel_text_clinic")}
          />
        </p>
      </div>
    </aside>
  );
}
