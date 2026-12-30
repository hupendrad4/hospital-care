import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

// @ts-expect-error plain build script without types
import { collect } from "../scripts/strings.mjs";
import { clock, gaps, hours, weekDays } from "../src/lib/roster";
import type { StaffDuty } from "../src/types";

test("a week crosses the new year", () => {
  assert.deepEqual(weekDays("2026-12-28").slice(3, 5), ["2026-12-31", "2027-01-01"]);
});

test("a night shift counts its real hours", () => {
  const night = { start: "2026-12-31T21:00:00+05:30", end: "2027-01-01T07:00:00+05:30" };
  const half = { start: "2026-12-31T09:00:00+05:30", end: "2026-12-31T12:30:00+05:30" };
  assert.equal(hours([night, half]), 13.5);
});

test("times are easy to read", () => {
  assert.deepEqual(["00:00", "07:00", "12:30", "21:00"].map(clock), [
    "12 AM",
    "7 AM",
    "12:30 PM",
    "9 PM",
  ]);
});

test("a gap is a ward and shift below its minimum on that day only", () => {
  const duty = (day: string, location: string) =>
    ({ day, shift: "m", location: { id: location, name: "" } }) as StaffDuty;
  const needs = [{ location: "a", shift: "m", minimum: 2 }];
  const duties = [duty("2026-12-28", "a"), duty("2026-12-28", "a"), duty("2026-12-29", "a"), duty("2026-12-29", "b")];
  assert.deepEqual(gaps("2026-12-28", needs, duties), []);
  assert.equal(gaps("2026-12-29", needs, duties)[0].planned, 1);
});

test("every text on screen is in the language file", () => {
  const saved = JSON.parse(
    readFileSync(new URL("../src/locale/en.json", import.meta.url), "utf8"),
  );
  assert.deepEqual(saved, collect());
});
