import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

// @ts-expect-error plain build script without types
import { collect } from "../scripts/strings.mjs";
import { byWard, canDeliver, clock, isWrong, needsLabel, placeOf, totalsOf } from "../src/lib/meals";
import type { Row } from "../src/types";

const row = (change: Partial<Row>) =>
  ({ ward: "A", bed: "1", state: "serve", status: "to_prepare", changes: [], ...change }) as Row;

test("times are easy to read", () => {
  assert.deepEqual(["00:05", "08:00", "12:30", "20:00"].map(clock), [
    "12:05 AM",
    "8:00 AM",
    "12:30 PM",
    "8:00 PM",
  ]);
});

test("a ward shows trays, and food already made for someone who may not have it", () => {
  const wards = byWard([
    row({}),
    row({ ward: "B", state: "nothing_by_mouth" }),
    row({ ward: "C", state: "no_diet" }),
    row({ ward: "D", state: "nothing_by_mouth", status: "prepared", changes: ["nothing_by_mouth"] }),
    row({ ward: "" }),
  ]);
  assert.deepEqual(wards.map(([ward]) => ward), ["A", "D", ""]);
});

test("a changed tray is never delivered with its ward", () => {
  const changed = row({ status: "prepared", changes: ["bed"] });
  assert.equal(canDeliver(changed), false);
  assert.equal(isWrong(changed), true);
  assert.equal(canDeliver(row({ status: "prepared" })), true);
  assert.equal(canDeliver(row({})), false);
  const early = row({ status: "prepared", wait_until: "2026-12-28T13:00:00+05:30" });
  assert.equal(canDeliver(early), false);
});

test("labels are only for food that will be served", () => {
  assert.equal(needsLabel(row({})), true);
  for (const state of ["nothing_by_mouth", "no_diet", "left"] as const)
    assert.equal(needsLabel(row({ state })), false);
  assert.equal(needsLabel(row({ status: "delivered" })), false);
});

test("totals count each diet and food choice, without those who get no food", () => {
  const normal = { diet: "Normal", choice: "vegetarian" } as const;
  assert.deepEqual(
    totalsOf([
      row({ diet: "Soft", choice: "egg" }),
      row(normal),
      row({ ...normal, status: "delivered" }),
      row({ ...normal, choice: "jain" }),
      row({ ...normal, state: "nothing_by_mouth" }),
      row({ ...normal, state: "left", status: "prepared" }),
      row({ diet: "", choice: "", state: "no_diet" }),
    ]),
    [
      { diet: "Normal", choice: "jain", count: 1 },
      { ...normal, count: 2 },
      { diet: "Soft", choice: "egg", count: 1 },
    ],
  );
});

test("a patient without a bed has no stray comma", () => {
  assert.equal(placeOf({ ward: "", bed: "" }), "");
  assert.equal(placeOf({ ward: "ICU", bed: "" }), "ICU");
});

test("every text on screen is in the language file", () => {
  const saved = JSON.parse(
    readFileSync(new URL("../src/locale/en.json", import.meta.url), "utf8"),
  );
  assert.deepEqual(saved, collect());
});
