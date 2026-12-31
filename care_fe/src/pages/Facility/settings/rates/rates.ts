import Decimal from "decimal.js";

import type { MonetaryComponent } from "@/types/base/monetaryComponent/monetaryComponent";

/** The accounts add-on's mark for GST that is already inside the price. */
const GST_INSIDE = "gst-inside";

type Parts = Pick<
  MonetaryComponent,
  "monetary_component_type" | "code" | "factor" | "amount"
>[];

const sum = (parts: Parts) =>
  parts.reduce((total, part) => total.plus(part.factor ?? 0), new Decimal(0));

export const taxInside = (parts: Parts) =>
  sum(parts.filter((part) => part.code?.code === GST_INSIDE));

/** Tax that is added on top of the price in the list. */
export const taxOnTop = (parts: Parts) =>
  taxInside(parts).isZero()
    ? sum(parts.filter((part) => part.monetary_component_type === "tax"))
    : new Decimal(0);

/**
 * The price as the hospital says it. When GST is inside, that is what the patient
 * pays, and the stored amount is less.
 */
export function listedPrice(parts: Parts): string {
  const base = parts.find((part) => part.monetary_component_type === "base");
  if (base?.amount == null) return "";
  return new Decimal(base.amount)
    .times(taxInside(parts).plus(100))
    .div(100)
    .toDecimalPlaces(2)
    .toString();
}

/** The same parts at another price. Tax, discounts and the rest stay. */
export function withPrice<T extends Parts[number]>(
  parts: T[],
  price: string,
): T[] {
  const amount = new Decimal(price)
    .times(100)
    .div(taxInside(parts).plus(100))
    .toDecimalPlaces(6)
    .toFixed();
  return [
    { monetary_component_type: "base", amount, conditions: [] } as unknown as T,
    ...parts.filter((part) => part.monetary_component_type !== "base"),
  ];
}

export const isPrice = (text: string) =>
  /^\d{1,10}(\.\d{1,2})?$/.test(text.trim());

export const samePrice = (a: string, b: string) =>
  a === b || (a !== "" && b !== "" && new Decimal(a).equals(b));

// --- The file ---------------------------------------------------------------

export const COLUMNS = ["Code", "Name", "Group", "Price"] as const;
export type Row = Record<(typeof COLUMNS)[number], string>;

// A name that starts like a formula would be run by the spreadsheet program.
const FORMULA = /^[=+\-@\t]/;

export function toCsv(rows: Row[]): string {
  const cell = (text: string) => {
    const safe = FORMULA.test(text) ? `'${text}` : text;
    return /[",\r\n]/.test(safe) ? `"${safe.replaceAll('"', '""')}"` : safe;
  };
  const lines = [
    COLUMNS.join(","),
    ...rows.map((row) => COLUMNS.map((column) => cell(row[column])).join(",")),
  ];
  // The mark makes Excel read rupee signs and Indian languages correctly.
  return `\uFEFF${lines.join("\r\n")}\r\n`;
}

function cells(text: string): string[][] {
  const first = text.slice(0, text.search(/[\r\n]|$/));
  // Excel writes semicolons or tabs in some countries.
  const separator = [";", "\t"].find(
    (mark) => first.includes(mark) && !first.includes(","),
  );
  const rows: string[][] = [[]];
  let value = "";
  let quoted = false;
  const end = () => {
    rows[rows.length - 1].push(value.trim());
    value = "";
  };
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (quoted) {
      if (c === '"' && text[i + 1] === '"') {
        value += '"';
        i++;
      } else if (c === '"') quoted = false;
      else value += c;
    } else if (c === '"' && !value) quoted = true;
    else if (c === (separator ?? ",")) end();
    else if (c === "\n") {
      end();
      rows.push([]);
    } else if (c !== "\r") value += c;
  }
  end();
  return rows.filter((row) => row.some(Boolean));
}

/** Null when the first line does not name the columns. */
export function fromCsv(text: string): Row[] | null {
  const [head = [], ...body] = cells(text.replace(/^\uFEFF/, ""));
  const names = head.map((name) => name.toLowerCase());
  const at = COLUMNS.map((column) => names.indexOf(column.toLowerCase()));
  if (at[1] < 0 || at[3] < 0) return null;
  return body.map(
    (row) =>
      Object.fromEntries(
        COLUMNS.map((column, i) => {
          const value = at[i] < 0 ? "" : (row[at[i]] ?? "");
          return [
            column,
            column === "Price"
              ? value.replace(/^(₹|rs\.?|inr)\s*/i, "").replace(/[,\s]/g, "")
              : value.replace(/^'(?=[=+\-@])/, ""),
          ];
        }),
      ) as Row,
  );
}

export interface Known {
  code: string;
  name: string;
  price: string;
}
export interface Plan<K extends Known> {
  change: { rate: K; price: string }[];
  add: Row[];
  /** Line numbers as a spreadsheet shows them, with a translation key. */
  wrong: { line: number; name: string; why: string }[];
  same: number;
}

/** What a file would do, before anything is saved. */
export function planImport<K extends Known>(
  rows: Row[],
  known: K[],
  groups: string[],
): Plan<K> {
  const plan: Plan<K> = { change: [], add: [], wrong: [], same: 0 };
  const byCode = new Map(known.map((rate) => [rate.code.toLowerCase(), rate]));
  const byName = new Map<string, K[]>();
  for (const rate of known) {
    const key = rate.name.trim().toLowerCase();
    byName.set(key, [...(byName.get(key) ?? []), rate]);
  }
  const group = new Set(groups.map((name) => name.toLowerCase()));
  const seen = new Set<string>();
  rows.forEach((row, index) => {
    const no = (why: string) =>
      plan.wrong.push({ line: index + 2, name: row.Name || row.Code, why });
    const named = byName.get(row.Name.toLowerCase()) ?? [];
    const rate = row.Code ? byCode.get(row.Code.toLowerCase()) : named[0];
    if (!row.Name && !row.Code) return no("rates_file_no_name");
    if (row.Code && !rate) return no("rates_file_unknown_code");
    if (!row.Code && named.length > 1) return no("rates_file_same_name");
    if (!isPrice(row.Price)) return no("rates_file_bad_price");
    const key = rate ? rate.code : `new ${row.Name.toLowerCase()}`;
    if (seen.has(key)) return no("rates_file_twice");
    seen.add(key);
    if (rate) {
      if (samePrice(rate.price, row.Price)) plan.same += 1;
      else plan.change.push({ rate, price: row.Price });
    } else if (row.Group && !group.has(row.Group.toLowerCase()))
      no("rates_file_no_group");
    else plan.add.push(row);
  });
  return plan;
}
