import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

// @ts-expect-error plain build script without types
import { collect } from "../scripts/strings.mjs";
import { byWard, monthName, monthRows, shiftMonth, toCsv } from "../src/lib/pay";
import type { Duty, Slip } from "../src/types";

test("every text on screen is in the language file", () => {
  const saved = JSON.parse(
    readFileSync(new URL("../src/locale/en.json", import.meta.url), "utf8"),
  );
  assert.deepEqual(saved, collect());
});

const slip = (name: string, lines: Slip["lines"], extra: Partial<Slip> = {}): Slip => ({
  user: { id: name, name, username: name },
  days: {
    month: 31, employed: 31, paid_leave: 0, unpaid_leave: 0, absent: 1, half: 0,
    not_marked: 0, unpaid: "1", paid: "30",
  },
  salary_parts: [],
  salary: "31000.00",
  cut: "1000.00",
  earned: "30000.00",
  lines,
  added: "0.00",
  deducted: "0.00",
  net: "30000.00",
  ...extra,
});

test("a cell that Excel would run as a formula is made plain text", () => {
  for (const bad of ["=1+1", "+1+1", "-1+1", "@SUM(A1)", " =1", "\t=1"])
    assert.ok(toCsv([[bad]]).replace(/^"/, "").startsWith("'"), bad);
  assert.equal(toCsv([["-12.50", 3, "a,b", 'say "hi"', null]]), '-12.50,3,"a,b","say ""hi""",');
  assert.equal(toCsv([["a\rb"]]), '"a\rb"');
});

test("the pay file has one column per named line and adds repeats exactly", () => {
  const add = (name: string, amount: string) =>
    ({ name, amount, direction: "add", percent: null }) as const;
  const rows = monthRows(
    [
      slip("Asha", [add("Bonus", "0.10"), add("Bonus", "0.20")]),
      slip("=Bina", [{ ...add("Fund", "50.00"), direction: "deduct" }], {
        paid_on: "2026-12-31",
        paid_method: "upi",
      }),
    ],
    (text) => text,
  );
  const column = (title: string) => rows.map((row) => row[rows[0].indexOf(title)]);
  assert.deepEqual(column("Bonus (added)").slice(1), ["0.30", "0.00"]);
  assert.deepEqual(column("Fund (deducted)").slice(1), ["0.00", "50.00"]);
  assert.deepEqual(column("Paid by").slice(1), ["", "UPI"]);
  assert.ok(rows.every((row) => row.length === rows[0].length));
  assert.match(toCsv(rows), /'=Bina/);
});

test("months move over the year end", () => {
  assert.equal(shiftMonth("2026-12", 1), "2027-01");
  assert.equal(shiftMonth("2026-01", -1), "2025-12");
  assert.equal(monthName("2026-12"), "December 2026");
});

test("people without a ward come last", () => {
  const duty = (id: string, name: string | null) =>
    ({ id, location: name && { id: name, name } }) as unknown as Duty;
  assert.deepEqual(
    byWard([duty("1", null), duty("2", "B"), duty("3", "A"), duty("4", "B")]).map(
      (ward) => [ward.name, ward.duties.length],
    ),
    [["A", 1], ["B", 2], [null, 1]],
  );
});
