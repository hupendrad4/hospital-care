import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

import { byWard, count, isWrongWard, money, nights, period, STATES } from "../src/lib/board";
import type { Bed } from "../src/types";
// @ts-expect-error plain build script without types
import { collect } from "../scripts/strings.mjs";

const bed = (name: string, state: Bed["state"], ward = "A"): Bed => ({
  id: name,
  name,
  ward: { id: ward, name: ward },
  category: null,
  state,
  booked_for_patient: false,
  occupant: null,
  reason: "",
  bookings: [],
});

test("nights are calendar nights, at least one", () => {
  assert.equal(nights("2026-12-28", "2026-12-29"), 1);
  assert.equal(nights("2026-12-28", "2026-12-28"), 1);
  assert.equal(nights("2026-12-30", "2027-01-02"), 3);
});

test("a one-night booking holds the bed through the night", () => {
  const { start, end } = period(
    "2026-12-28",
    "2026-12-29",
    new Date(2026, 11, 28, 18),
  );
  const twoAtNight = new Date(2026, 11, 29, 2);
  assert.ok(new Date(start) < twoAtNight && twoAtNight < new Date(end));
});

test("a booking from today starts now, a later one at the changeover", () => {
  const now = new Date(2026, 11, 28, 15);
  assert.equal(period("2026-12-28", "2026-12-29", now).start, now.toISOString());
  assert.equal(
    period("2026-12-30", "2026-12-31", now).start,
    new Date(2026, 11, 30, 10).toISOString(),
  );
});

test("beds are counted, grouped and in number order", () => {
  const beds = [bed("B-10", "free"), bed("B-2", "occupied"), bed("C-1", "free", "B")];
  assert.equal(count(beds).free, 2);
  assert.deepEqual(byWard(beds).map((w) => w.beds.map((b) => b.name)), [
    ["B-2", "B-10"],
    ["C-1"],
  ]);
});

test("rupees are grouped the Indian way", () => {
  assert.equal(money("125000"), "₹1,25,000");
});

test("states match the server's", () => {
  const source = readFileSync(
    new URL("../../backend/src/care_beds/beds.py", import.meta.url),
    "utf8",
  );
  for (const state of STATES) assert.ok(source.includes(`"${state}"`), state);
});

test("en.json has every string (npm run i18n)", () => {
  const saved = JSON.parse(
    readFileSync(new URL("../src/locale/en.json", import.meta.url), "utf8"),
  );
  assert.deepEqual(saved, collect());
});

test("a man in a women's ward, or the reverse, is pointed out", () => {
  assert.equal(isWrongWard("Female Medical Ward", "male"), true);
  assert.equal(isWrongWard("Male Medical Ward", "female"), true);
  assert.equal(isWrongWard("Maternity Ward", "male"), true);
  assert.equal(isWrongWard("महिला वॉर्ड", "male"), true);
  assert.equal(isWrongWard("Female Medical Ward", "female"), false);
  assert.equal(isWrongWard("Women's Ward", "female"), false);
});

test("no warning when the ward or the patient does not say", () => {
  for (const ward of ["Surgical Ward", "Male and Female Ward", "Mental Health", null])
    assert.equal(isWrongWard(ward, "male"), false);
  assert.equal(isWrongWard("Female Medical Ward", "transgender"), false);
  assert.equal(isWrongWard("Female Medical Ward", null), false);
});
