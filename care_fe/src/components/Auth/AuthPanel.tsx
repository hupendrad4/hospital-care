import { useTranslation } from "react-i18next";

import { useIsOff } from "@/features";

// Three wards of beds: how many rows, and which beds are taken (row * 8 + place).
const WARDS = [
  { rows: 3, taken: [0, 1, 2, 4, 7, 8, 9, 11, 12, 16, 19, 21], full: [] },
  { rows: 2, taken: [0, 3, 4, 5, 9, 10, 14], full: [6] },
  { rows: 3, taken: [1, 2, 5, 8, 10, 13, 15, 17, 18, 22], full: [3, 12] },
];
const STEP = 46;

/** The picture beside the sign-in form on wide screens: a ward plan seen from above. */
export function AuthPanel() {
  const { t } = useTranslation();
  const beds = !useIsOff()("beds");
  let top = 0;
  return (
    <aside className="hidden w-[46%] max-w-3xl flex-col justify-between gap-10 bg-[#0c4847] p-12 text-white lg:flex">
      <svg
        aria-hidden="true"
        viewBox="0 0 368 460"
        className="mx-auto min-h-0 w-full max-w-lg flex-1"
      >
        {WARDS.map((ward, index) => {
          const y = top;
          top += ward.rows * STEP + 30;
          return (
            <g key={index} transform={`translate(0 ${y})`}>
              <path d={`M0 0H${8 * STEP}`} stroke="#3f8f86" strokeWidth="1.5" />
              {Array.from({ length: ward.rows * 8 }, (_, bed) => {
                const taken = ward.taken.includes(bed);
                const full = ward.full.includes(bed);
                return (
                  <g
                    key={bed}
                    transform={`translate(${(bed % 8) * STEP + 7} ${Math.floor(bed / 8) * STEP + 12})`}
                  >
                    <rect
                      width="32"
                      height="32"
                      rx="5"
                      fill={full ? "#dd7650" : taken ? "#bfe3dc" : "none"}
                      stroke={full ? "#dd7650" : taken ? "#bfe3dc" : "#3f8f86"}
                      strokeWidth="1.5"
                    />
                    <path
                      d="M8 9h16"
                      stroke={taken || full ? "#0c4847" : "#3f8f86"}
                      strokeWidth="3"
                      strokeLinecap="round"
                    />
                  </g>
                );
              })}
            </g>
          );
        })}
      </svg>
      <div>
        <p className="[font-family:var(--font-heading)] text-4xl leading-12 font-bold text-balance">
          {t(beds ? "auth_panel_title" : "auth_panel_title_clinic")}
        </p>
        <p className="mt-3 text-base text-[#bfe3dc]">
          {t(beds ? "auth_panel_text" : "auth_panel_text_clinic")}
        </p>
      </div>
    </aside>
  );
}
