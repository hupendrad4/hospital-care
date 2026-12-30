import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

// @ts-expect-error plain build script without types
import { collect } from "../scripts/strings.mjs";
import {
  choiceSteps,
  countOf,
  mayStart,
  showGroup,
  tidyNumber,
  unitStatus,
  usableSamples,
} from "../src/lib/blood";
import type { Blood } from "../src/types";

const stops = (...codes: string[]) => codes.map((code) => ({ code, text: code }));
const bag = { component: "red_cells", group: "O-", kept: false };
const check = (mine: boolean, fresh = true) => ({ name: "", at: "", mine, fresh });

test("a bag is given out only when kept and nothing speaks against it", () => {
  assert.equal(choiceSteps({ ...bag, kept: true, stops: [] }).give, true);
  assert.equal(choiceSteps({ ...bag, stops: [] }).give, false);
  assert.equal(choiceSteps({ ...bag, kept: true, stops: stops("crossmatch_missing") }).give, false);
  assert.equal(choiceSteps({ ...bag, stops: stops("crossmatch_missing") }).keep, true);
  assert.equal(choiceSteps({ ...bag, stops: stops("abo") }).keep, false);
});

test("emergency is never offered for a wrong or unsafe bag", () => {
  for (const code of ["abo", "expired", "reactive", "not_ready", "reserved", "status", "component", "crossmatch_bad"])
    assert.equal(choiceSteps({ ...bag, stops: stops("crossmatch_missing", code) }).emergency, false, code);
  assert.equal(choiceSteps({ ...bag, stops: stops("group_unknown", "crossmatch_missing") }).emergency, true);
  assert.equal(choiceSteps({ ...bag, kept: true, stops: [] }).emergency, false);
  const unknown = stops("group_unknown");
  assert.equal(choiceSteps({ ...bag, group: "A-", stops: unknown }).emergency, false);
  assert.equal(choiceSteps({ ...bag, component: "whole_blood", stops: unknown }).emergency, false);
  assert.equal(choiceSteps({ ...bag, component: "plasma", stops: unknown }).emergency, false);
});

test("two people must have checked just now, one of them the person starting", () => {
  assert.equal(mayStart([]), false);
  assert.equal(mayStart([check(true), check(true)]), false);
  assert.equal(mayStart([check(false), check(false)]), false);
  assert.equal(mayStart([check(true), check(false, false)]), false);
  assert.equal(mayStart([check(true), check(false)]), true);
});

test("an unsafe or expired bag is never called ready", () => {
  const unit = { status: "available" as const, expired: false };
  assert.equal(unitStatus(unit).name, "Ready");
  assert.equal(unitStatus({ ...unit, expired: true }).name, "Expired");
  assert.equal(unitStatus({ ...unit, expired: true, stopped: true }).name, "Do not use");
  assert.equal(unitStatus({ status: "transfused", expired: true }).name, "Used");
});

test("only fresh samples can be cross-matched", () => {
  const now = Date.parse("2026-12-28T12:00:00+05:30");
  const sample = (collected_at: string) => ({ id: collected_at, collected_at });
  const blood = {
    samples: [sample("2026-12-26T12:00:00+05:30"), sample("2026-12-26T12:00:01+05:30")],
  } as Blood;
  assert.equal(usableSamples(blood, 48, now).length, 1);
});

test("groups, numbers and counts", () => {
  assert.equal(showGroup("AB-"), "AB −");
  assert.equal(showGroup("O+"), "O +");
  assert.equal(tidyNumber(" ab 12-c "), "AB12-C");
  const rows = [{ component: "plasma", group: "O-", count: 3 }];
  assert.equal(countOf(rows, "plasma", "O-"), 3);
  assert.equal(countOf(rows, "plasma", "O+"), 0);
});

test("every text on screen is in the language file", () => {
  const saved = JSON.parse(
    readFileSync(new URL("../src/locale/en.json", import.meta.url), "utf8"),
  );
  assert.deepEqual(saved, collect());
});
