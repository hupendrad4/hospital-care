import assert from "node:assert/strict";
import { test } from "node:test";
import { errorMessage, RequestError, withQuery } from "../src/api/client.ts";
import { formatDate } from "../src/lib/dates.ts";
import { label } from "../src/lib/labels.ts";
import {
  formatMoney,
  fromPaise,
  isAmount,
  sumPaise,
  toPaise,
} from "../src/lib/money.ts";

test("money keeps every paisa, beyond float precision", () => {
  assert.equal(toPaise("0.29"), 29n);
  assert.equal(toPaise("12.5"), 1250n);
  assert.equal(fromPaise(sumPaise(["0.10", "0.20"])), "0.30");
  assert.equal(
    fromPaise(sumPaise(["90071992547409.93", "0.01"])),
    "90071992547409.94",
  );
  assert.equal(fromPaise(-5n), "-0.05");
});

test("money is shown with Indian grouping", () => {
  assert.equal(formatMoney("1234567.50"), "₹12,34,567.50");
  assert.equal(formatMoney("90071992547409.93"), "₹9,00,71,99,25,47,409.93");
  assert.equal(formatMoney(null), "-");
});

test("only plain amounts are accepted", () => {
  for (const good of ["0", "12", "12.3", "12.34", " 7 "])
    assert(isAmount(good), good);
  for (const bad of ["", "-1", "1e3", "1,000", "1.234", "abc"])
    assert(!isAmount(bad), bad);
});

test("dates are not shifted by the time zone", () => {
  assert.equal(formatDate("2026-12-11"), "11 Dec 2026");
  assert.equal(formatDate("2026-09-09"), "9 Sep 2026");
  assert.equal(formatDate(null), "-");
});

test("labels read as words", () => {
  assert.equal(label("partially_approved"), "Partially approved");
  assert.equal(label("tpa"), "TPA");
});

test("CARE's error shapes give a readable message", () => {
  assert.equal(errorMessage({ detail: "No" }, 403), "No");
  assert.equal(
    errorMessage(
      { errors: [{ type: "validation_error", msg: "Too much" }] },
      400,
    ),
    "Too much",
  );
  assert.equal(
    errorMessage({ errors: [{ loc: ["requested_amount"], msg: "Bad" }] }, 400),
    "requested amount: Bad",
  );
  assert.match(errorMessage({}, 423), /Try again/);
  assert.match(errorMessage(null, 502), /502/);
});

test("only an expired session is left to CARE's own message", () => {
  assert.equal(new RequestError({ detail: "No" }, 400).silent, true);
  assert.equal(new RequestError({ detail: "No" }, 401).silent, false);
});

test("empty filters are left out of the address", () => {
  assert.equal(
    withQuery("claim/", { status: "", offset: 0 }),
    "claim/?offset=0",
  );
  assert.equal(withQuery("claim/", {}), "claim/");
});
