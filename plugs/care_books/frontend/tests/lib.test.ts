import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

// @ts-expect-error plain build script without types
import { collect } from "../scripts/strings.mjs";
import {
  minus,
  money,
  monthDates,
  points,
  recentMonths,
  shift,
  sumNotes,
  ticks,
} from "../src/lib/money";

test("a month ends on its last day, or today", () => {
  assert.deepEqual(monthDates("2026-02", "2026-12-28"), {
    first: "2026-02-01",
    last: "2026-02-28",
  });
  assert.equal(monthDates("2025-12", "2026-12-28").last, "2025-12-31");
  assert.equal(monthDates("2026-12", "2026-12-28").last, "2026-12-28");
});

test("the list of months crosses the new year", () => {
  assert.deepEqual(recentMonths("2026-02-10", 3), ["2026-02", "2026-01", "2025-12"]);
});

test("counted cash has no rounding errors", () => {
  assert.equal(sumNotes({ "500": "2", "10": "3", "1": "" }, "0.1"), 1030.1);
  assert.equal(minus(0.3, 0.1), 0.2);
  assert.equal(minus(1030.1, 1030.1), 0);
});

test("paise are shown only when there are some", () => {
  assert.equal(money(125000).replace(/\s/g, ""), "₹1,25,000");
  assert.equal(money(99.5).replace(/\s/g, ""), "₹99.50");
});

test("the chart keeps every rupee and covers the largest day", () => {
  const days = Array.from({ length: 31 }, (_, i) => ({ date: shift("2026-01-01", i) }));
  assert.equal(points(days, () => [1]).length, 31);
  assert.ok(ticks(43038).at(-1)! >= 43038);
});

test("every text on screen is in the language file", () => {
  const saved = JSON.parse(
    readFileSync(new URL("../src/locale/en.json", import.meta.url), "utf8"),
  );
  assert.deepEqual(saved, collect());
});
