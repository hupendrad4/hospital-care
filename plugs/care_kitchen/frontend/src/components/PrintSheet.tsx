import { useEffect, useEffectEvent } from "react";
import { createPortal } from "react-dom";

import { PlateText } from "@/components/PlateText";
import { formatDate, formatDateTime, formatTime } from "@/lib/format";
import { useT } from "@/lib/kitchen";
import { byWard, CHOICES, isWrong, needsLabel, placeOf, STATUSES, totalsOf } from "@/lib/meals";
import type { MealList, Row } from "@/types";

export type PrintKind = "list" | "labels";

/** Opens the print window for a list or for tray labels, then goes away. */
export function PrintSheet({
  kind,
  data,
  ward,
  onDone,
}: {
  kind: PrintKind;
  data: MealList;
  /** Set when only one ward is printed. */
  ward: string;
  onDone: () => void;
}) {
  const t = useT();
  const done = useEffectEvent(onDone);
  useEffect(() => {
    const finish = () => done();
    window.addEventListener("afterprint", finish);
    // After the browser has drawn the sheet.
    const timer = window.setTimeout(() => window.print(), 100);
    return () => {
      window.clearTimeout(timer);
      window.removeEventListener("afterprint", finish);
    };
  }, []);
  const meal = `${data.meal.name}, ${formatDate(data.meal.serve)}`;
  const title = ward ? `${meal}, ${ward}` : meal;
  return createPortal(
    // CARE prints only what has this id.
    <div id="section-to-print" className="care-kitchen-print">
      {kind === "list" ? (
        <PrintedList data={data} title={title} />
      ) : (
        <ul className="grid grid-cols-2 gap-2">
          {data.rows.filter(needsLabel).map((row) => (
            <li
              key={row.encounter}
              className="break-inside-avoid rounded border border-black p-3"
            >
              <p className="text-lg leading-6 font-bold">{row.name}</p>
              <p className="font-semibold">{placeOf(row) || t("No bed yet")}</p>
              <PlateText plate={row} />
              <Wait row={row} />
              <p className="mt-1 text-xs">{meal}</p>
            </li>
          ))}
        </ul>
      )}
      {kind === "labels" && (
        <p className="mt-2 text-xs">
          {t("Printed {{time}}. Diets can change: check the list on the screen before serving.", {
            time: formatDateTime(data.now),
          })}
        </p>
      )}
    </div>,
    document.body,
  );
}

function Wait({ row }: { row: Row }) {
  const t = useT();
  if (!row.wait_until) return null;
  return (
    <p className="text-sm font-bold">
      {t("Nothing by mouth until {{time}}. Do not deliver before then", {
        time: formatTime(row.wait_until),
      })}
    </p>
  );
}

function PrintedList({ data, title }: { data: MealList; title: string }) {
  const t = useT();
  const held = data.rows.filter((row) => row.state === "nothing_by_mouth");
  const missing = data.rows.filter((row) => row.state === "no_diet");
  const extras = data.extras.filter((extra) => !extra.left);
  return (
    <div className="flex flex-col gap-3 text-sm">
      <div>
        <h1 className="text-xl leading-7 font-bold">{title}</h1>
        <p>
          {t("Printed {{time}}. Diets can change: check the list on the screen before serving.", {
            time: formatDateTime(data.now),
          })}
        </p>
        <p className="mt-1">
          {totalsOf(data.rows)
            .map((total) => `${total.diet}, ${t(CHOICES[total.choice])}: ${total.count}`)
            .join(" · ")}
        </p>
      </div>
      {held.length > 0 && (
        <div className="break-inside-avoid border-2 border-black p-2">
          <h2 className="text-base leading-6 font-bold">
            {t("NOTHING BY MOUTH. Do not give food or drink")}
          </h2>
          <ul>
            {held.map((row) => (
              <li key={row.encounter}>
                <b>{row.name}</b>, {placeOf(row) || t("No bed yet")}
              </li>
            ))}
          </ul>
        </div>
      )}
      {missing.length > 0 && (
        <div className="break-inside-avoid border border-black p-2">
          <h2 className="text-base leading-6 font-bold">
            {t("No diet order. Ask the nurse")}
          </h2>
          <ul>
            {missing.map((row) => (
              <li key={row.encounter}>
                <b>{row.name}</b>, {placeOf(row) || t("No bed yet")}
              </li>
            ))}
          </ul>
        </div>
      )}
      {byWard(data.rows.filter((row) => row.state === "serve")).map(([ward, rows]) => (
        <table key={ward} className="w-full border-collapse">
          <caption className="text-left text-base font-bold">
            {ward || t("No bed yet")} ({rows.length})
          </caption>
          <thead>
            <tr className="border-b border-black text-left">
              <th scope="col" className="w-1/6 p-1">{t("Bed")}</th>
              <th scope="col" className="w-1/4 p-1">{t("Patient")}</th>
              <th scope="col" className="p-1">{t("Diet")}</th>
              <th scope="col" className="w-1/6 p-1">{t("Status")}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr
                key={row.encounter}
                className="break-inside-avoid border-b border-gray-400 align-top"
              >
                <td className="p-1">{row.bed || "–"}</td>
                <td className="p-1 font-semibold">{row.name}</td>
                <td className="p-1">
                  <PlateText plate={row} />
                  <Wait row={row} />
                </td>
                <td className="p-1">
                  {t(STATUSES[row.status])}
                  {isWrong(row) && <b className="block">{t("Changed. Check the tray")}</b>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      ))}
      {extras.length > 0 && (
        <div className="break-inside-avoid">
          <h2 className="text-base leading-6 font-bold">{t("Meals for visitors")}</h2>
          <ul>
            {extras.map((extra) => (
              <li key={extra.id}>
                {extra.quantity} × {t(CHOICES[extra.choice])}, {placeOf(extra)} (
                {t("visitor of {{name}}", { name: extra.name })})
                {extra.note && `. ${extra.note}`}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
