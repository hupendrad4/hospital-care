import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

// @ts-expect-error plain build script without types
import { collect } from "../scripts/strings.mjs";
import {
  duration,
  example,
  minutesBetween,
  nextStep,
  STEPS,
  tileState,
} from "../src/lib/trips";
import type { BoardVehicle } from "../src/types";

test("steps go one by one and then stop", () => {
  assert.equal(nextStep("requested"), "assigned");
  assert.equal(nextStep("arrived"), "finished");
  assert.equal(nextStep("finished"), undefined);
  assert.equal(nextStep("cancelled"), undefined);
  assert.equal(STEPS.length, 7);
});

test("waiting time is easy to read", () => {
  assert.deepEqual([0, 45, 60, 125, 3000].map(duration), [
    "0 min",
    "45 min",
    "1 h",
    "2 h 5 min",
    "2 days",
  ]);
  assert.equal(
    minutesBetween("2026-12-31T23:50:00+05:30", "2027-01-01T00:10:00+05:30"),
    20,
  );
});

test("a tile shows the trip first, then the state, then a trip soon", () => {
  const now = "2026-12-28T10:00:00+05:30";
  const vehicle = (extra: object) =>
    ({ state: "available", trip: null, next: null, ...extra }) as BoardVehicle;
  assert.equal(tileState(vehicle({}), now), "available");
  assert.equal(tileState(vehicle({ trip: {} }), now), "out");
  assert.equal(tileState(vehicle({ state: "servicing", next: now }), now), "servicing");
  assert.equal(
    tileState(vehicle({ next: "2026-12-28T10:30:00+05:30" }), now),
    "assigned",
  );
  assert.equal(
    tileState(vehicle({ next: "2026-12-29T10:30:00+05:30" }), now),
    "available",
  );
});

test("the example price matches the server's rule", () => {
  assert.equal(example("800.00", 10, "20", 23), 1060);
  assert.equal(example("800.00", 10, "20", 5), 800);
});

test("every text on screen is in the language file", () => {
  const saved = JSON.parse(
    readFileSync(new URL("../src/locale/en.json", import.meta.url), "utf8"),
  );
  assert.deepEqual(saved, collect());
});
