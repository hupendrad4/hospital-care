import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

import { errorMessage } from "../src/lib/api";
import {
  dayWindow,
  formatDate,
  shiftDay,
  toDateTimeInput,
} from "../src/lib/format";
import { NEXT, NOTE_FIELDS } from "../src/lib/labels";
// @ts-expect-error plain build script without types
import { collect } from "../scripts/strings.mjs";

test("reads every error shape CARE returns", () => {
  assert.equal(errorMessage({ detail: "Room is booked" }), "Room is booked");
  assert.equal(
    errorMessage({ errors: [{ type: "validation_error", msg: ["No reason"] }] }),
    "No reason",
  );
  assert.equal(
    errorMessage({ errors: [{ loc: ["scheduled_end"], msg: "Value error, Bad" }] }),
    "scheduled end: Bad",
  );
  assert.equal(errorMessage(null), null);
});

test("days are local and cross month ends", () => {
  const { start, end } = dayWindow("2026-02-28");
  assert.equal(start.getHours(), 0);
  assert.equal(end.getDate(), 1);
  assert.equal(shiftDay("2026-12-31", 1), "2027-01-01");
  assert.equal(shiftDay("2026-03-01", -1), "2026-02-28");
});

test("date and time inputs round-trip", () => {
  const value = "2026-12-28T09:05";
  assert.equal(toDateTimeInput(new Date(value).toISOString()), value);
  assert.match(formatDate("2026-12-11T10:00:00Z"), /Dec/);
});

test("labels match the server's stages, transitions and required fields", () => {
  const backend = (name: string) =>
    readFileSync(
      new URL(`../../backend/src/care_theatre/${name}`, import.meta.url),
      "utf8",
    );
  const constants = backend("constants.py");
  for (const { to, stage } of Object.values(NEXT))
    assert.ok(constants.includes(`S.${to}: "${stage}"`), `${to} needs ${stage}`);
  const specs = backend("specs.py");
  for (const field of Object.values(NOTE_FIELDS).flat())
    assert.match(specs, new RegExp(`\\n    ${field.key}: `), field.key);
});

test("en.json has every string (npm run i18n)", () => {
  const saved = JSON.parse(
    readFileSync(new URL("../src/locale/en.json", import.meta.url), "utf8"),
  );
  assert.deepEqual(saved, collect());
});
