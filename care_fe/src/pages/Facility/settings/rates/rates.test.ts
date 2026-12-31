import assert from "node:assert/strict";
import test from "node:test";

import {
  fromCsv,
  isPrice,
  listedPrice,
  planImport,
  taxOnTop,
  toCsv,
  withPrice,
} from "./rates";

type Parts = Parameters<typeof withPrice>[0];
const base = (amount: string) =>
  ({ monetary_component_type: "base", amount }) as Parts[number];
const inside = {
  monetary_component_type: "surcharge",
  code: { code: "gst-inside" },
  factor: "5",
} as Parts[number];
const tax = { monetary_component_type: "tax", factor: "2.5" } as Parts[number];

test("GST inside: the patient's price is shown and kept", () => {
  const parts = [base("1.904762"), inside, tax, tax];
  assert.equal(listedPrice(parts), "2");
  const changed = withPrice(parts, "3.15");
  assert.equal(changed[0].amount, "3");
  assert.equal(listedPrice(changed), "3.15");
  assert.deepEqual(changed.slice(1), parts.slice(1));
  assert.ok(taxOnTop(parts).isZero());
});

test("GST on top: the price is before tax", () => {
  const parts = [base("6500"), tax, tax];
  assert.equal(listedPrice(parts), "6500");
  assert.equal(taxOnTop(parts).toString(), "5");
  assert.equal(withPrice(parts, "7000")[0].amount, "7000");
});

test("every price from 0.01 comes back as typed with 5, 12 and 18 % inside", () => {
  for (const factor of ["5", "12", "18"])
    for (let paise = 1; paise < 20000; paise += 7) {
      const price = (paise / 100).toString();
      const parts = withPrice([base("1"), { ...inside, factor }], price);
      assert.equal(listedPrice(parts), price);
    }
});

test("prices", () => {
  for (const good of ["0", "550", "12.5", "12.55"]) assert.ok(isPrice(good));
  for (const bad of ["", "-1", "1.234", "abc", "1e5"]) assert.ok(!isPrice(bad));
});

test("a file survives the round trip", () => {
  const rows = [
    { Code: "a", Name: 'Room, "AC"', Group: "Beds", Price: "1500" },
    { Code: "b", Name: "=SUM(A1)", Group: "", Price: "2.5" },
    { Code: "c", Name: "बेड\nशुल्क", Group: "", Price: "0" },
  ];
  assert.deepEqual(fromCsv(toCsv(rows)), rows);
});

test("reads what people really send", () => {
  assert.deepEqual(fromCsv("name;price\nECG;₹ 1,200.50\n;\n"), [
    { Code: "", Name: "ECG", Group: "", Price: "1200.50" },
  ]);
  assert.equal(fromCsv("hello,world\n1,2"), null);
});

test("says what the file would do", () => {
  const known = [
    { code: "ecg", name: "ECG", price: "300" },
    { code: "x1", name: "X-ray", price: "500" },
    { code: "x2", name: "X-ray", price: "700" },
  ];
  const row = (Code: string, Name: string, Price: string, Group = "") => ({
    Code,
    Name,
    Price,
    Group,
  });
  const plan = planImport(
    [
      row("ecg", "ECG", "350"),
      row("ECG", "ECG", "360"),
      row("x1", "", "500.00"),
      row("", "x-ray", "1"),
      row("zz", "Echo", "1"),
      row("", "Echo", "1200", "tests"),
      row("", "MRI", "1", "Nowhere"),
      row("", "CT", "free"),
      row("", "", "5"),
    ],
    known,
    ["Tests"],
  );
  assert.deepEqual(
    plan.change.map((c) => [c.rate.code, c.price]),
    [["ecg", "350"]],
  );
  assert.equal(plan.same, 1);
  assert.deepEqual(
    plan.add.map((r) => r.Name),
    ["Echo"],
  );
  assert.deepEqual(
    plan.wrong.map((w) => [w.line, w.why]),
    [
      [3, "rates_file_twice"],
      [5, "rates_file_same_name"],
      [6, "rates_file_unknown_code"],
      [8, "rates_file_no_group"],
      [9, "rates_file_bad_price"],
      [10, "rates_file_no_name"],
    ],
  );
});
