import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

// @ts-expect-error plain build script without types
import { collect } from "../scripts/strings.mjs";
import { headline, points, shift, ticks, toCsv } from "../src/lib/report";

const days = (count: number, first = "2026-01-01") =>
  Array.from({ length: count }, (_, i) => ({ date: shift(first, i), n: 1 }));

test("moving a day crosses months and years", () => {
  assert.equal(shift("2026-03-01", -1), "2026-02-28");
  assert.equal(shift("2026-12-31", 1), "2027-01-01");
});

test("many days are joined into weeks and months without losing any", () => {
  for (const [count, columns] of [
    [1, 1],
    [31, 31],
    [32, 5],
    [120, 18],
    [365, 12],
  ]) {
    const found = points(days(count), (day) => [day.n]);
    assert.equal(found.length, columns, String(count));
    assert.equal(
      found.reduce((sum, point) => sum + point.values[0], 0),
      count,
    );
  }
});

test("the axis has a few round numbers and covers the largest value", () => {
  assert.deepEqual(ticks(0), [0, 1]);
  assert.deepEqual(ticks(3), [0, 1, 2, 3]);
  assert.deepEqual(ticks(43038), [0, 20000, 40000, 60000]);
  for (const n of [1, 7, 99, 100, 12345]) {
    assert.ok(ticks(n).at(-1)! >= n);
    assert.ok(ticks(n).length <= 6);
  }
});

test("Excel text keeps commas and quotes in one cell", () => {
  assert.equal(toCsv([["a,b", 'c"d', 5, null]]), '"a,b","c""d",5,');
});

test("every text on screen is in the language file", () => {
  const saved = JSON.parse(
    readFileSync(new URL("../src/locale/en.json", import.meta.url), "utf8"),
  );
  assert.deepEqual(saved, collect());
});

test("the headline says the most pressing thing about beds", () => {
  const row = (name: string, total: number, free: number) => ({
    name, total, free, occupied: total - free, reserved: 0, cleaning: 0, out_of_use: 0,
  });
  const say = (...rows: ReturnType<typeof row>[]) => {
    const sum = (key: "total" | "free") => rows.reduce((all, r) => all + r[key], 0);
    return headline({ ...row("", sum("total"), sum("free")), categories: rows });
  };
  assert.deepEqual(say(row("ICU", 6, 3), row("Ward", 64, 43)), {
    text: "{{free}} of {{total}} beds are free", values: { free: 46, total: 70 },
  });
  assert.equal(say(row("Ward", 70, 7)).text, "Only {{free}} of {{total}} beds are free");
  assert.deepEqual(say(row("ICU", 6, 0), row("Ward", 64, 43)), {
    text: "No free bed in {{name}}", values: { name: "ICU" },
  });
  assert.equal(say(row("ICU", 6, 0), row("A", 2, 0), row("B", 9, 1)).values.number, 2);
  assert.equal(say(row("ICU", 6, 0)).text, "No bed is free");
  // A category without any beds is not a full one.
  assert.equal(say(row("Deluxe", 0, 0), row("Ward", 10, 9)).values.free, 9);
  assert.match(String(headline(undefined, 500).values.amount), /500/);
});
