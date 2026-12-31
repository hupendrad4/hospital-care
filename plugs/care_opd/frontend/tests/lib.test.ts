import assert from "node:assert/strict";
import { rupees, upiLink } from "../src/lib/money";
import { readFileSync } from "node:fs";
import test from "node:test";

// @ts-expect-error plain build script without types
import { collect } from "../scripts/strings.mjs";
import { busyFirst, phoneOf, split } from "../src/lib/today";
import type { Patient } from "../src/types";

const patient = (doctor: string, state: Patient["state"]) => ({ doctor, state }) as Patient;

test("a phone number is accepted however it is typed", () => {
  for (const typed of ["9000000001", "09000000001", "+91 90000 00001", "919000000001", "90000-00001"])
    assert.equal(phoneOf(typed), "+919000000001");
  assert.equal(phoneOf("+9779800000000"), "+9779800000000");
  for (const typed of ["", "90000", "1234567890", "90000000012", "abcdefghij"])
    assert.equal(phoneOf(typed), null);
});

test("every patient is in one list, and a doctor can be chosen", () => {
  const all = [patient("a", "waiting"), patient("b", "missed"), patient("a", "done")];
  const sizes = (doctor: string) =>
    Object.values(split(all, doctor)).map((list) => list.length);
  assert.deepEqual(sizes(""), [0, 1, 0, 2]);
  assert.deepEqual(sizes("a"), [0, 1, 0, 1]);
});

test("doctors with patients come first", () => {
  const doctors = ["a", "b"].map((id) => ({ id, name: id, room: null }));
  const list = busyFirst(doctors, [patient("b", "waiting"), patient("b", "expected")]);
  assert.deepEqual(list.map((d) => [d.id, d.waiting]), [["b", 1], ["a", 0]]);
});

test("the English texts are up to date", () => {
  const saved = JSON.parse(readFileSync(new URL("../src/locale/en.json", import.meta.url), "utf8"));
  assert.deepEqual(saved, collect());
});

test("a UPI link has the exact amount and safe text", () => {
  assert.equal(
    upiLink({ id: "care@bank", name: "City & Sons" }, "550.000000", "OPD 1a2b"),
    "upi://pay?pa=care@bank&pn=City%20%26%20Sons&am=550.00&cu=INR&tn=OPD%201a2b",
  );
  assert.equal(rupees("550.000000"), "₹550");
  assert.equal(rupees(1250.5), "₹1,250.50");
});
