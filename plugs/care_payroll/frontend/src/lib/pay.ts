import type { Duty, PayLine, PayPerson, Slip, State } from "@/types";

const label = (text: string) => text;

export const KINDS: Record<string, string> = {
  casual: label("Casual leave"),
  sick: label("Sick leave"),
  earned: label("Earned leave"),
  maternity: label("Maternity leave"),
  other: label("Other leave"),
  unpaid: label("Unpaid leave"),
};
export const ITEMS = {
  pf: label("Provident fund (PF)"),
  esi: label("ESI"),
  pt: label("Professional tax"),
  tds: label("Income tax (TDS)"),
} as const;
export const METHODS: Record<string, string> = {
  bank: label("Bank transfer"),
  cash: label("Cash"),
  cheque: label("Cheque"),
  upi: label("UPI"),
  other: label("Other way"),
};
export const STATES = {
  worked: { name: label("Present"), tone: "green" },
  half: { name: label("Half day"), tone: "orange" },
  absent: { name: label("Absent"), tone: "danger" },
  not_marked: { name: label("Not marked"), tone: "yellow" },
  missing: { name: label("Not here yet"), tone: "danger" },
  due: { name: label("Starting now"), tone: "blue" },
  later: { name: label("Later"), tone: "secondary" },
} as const satisfies Record<State, { name: string; tone: string }>;

/** The person arrived, the shift is over, and nobody said when they left. */
export const noLeaving = (duty: Duty, now: string) =>
  duty.state === "worked" &&
  !!duty.arrived_at &&
  !duty.left_at &&
  !duty.marked_by &&
  Date.parse(duty.end) < Date.parse(now);

export function byWard(duties: Duty[]) {
  const wards = new Map<string, { name: string | null; duties: Duty[] }>();
  for (const duty of duties) {
    const key = duty.location?.id ?? "";
    if (!wards.has(key))
      wards.set(key, { name: duty.location?.name ?? null, duties: [] });
    wards.get(key)!.duties.push(duty);
  }
  return [...wards.entries()]
    .map(([id, ward]) => ({ id, ...ward }))
    .sort((a, b) =>
      a.name === null ? 1 : b.name === null ? -1 : a.name.localeCompare(b.name),
    );
}

const rupees = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
});
export const money = (value: string) => rupees.format(Number(value));

export function shiftMonth(month: string, by: number) {
  const [year, number] = month.split("-").map(Number);
  const index = year * 12 + number - 1 + by;
  return `${Math.floor(index / 12)}-${String((index % 12) + 1).padStart(2, "0")}`;
}
export function monthName(month: string) {
  const [year, number] = month.split("-").map(Number);
  return new Intl.DateTimeFormat("en-IN", {
    month: "long",
    year: "numeric",
  }).format(new Date(year, number - 1, 1));
}

/** The salary in force on a day. The history is newest first. */
export const salaryOn = (person: PayPerson, day: string) =>
  person.salaries.find((row) => row.start <= day);

export const lineApplies = (person: PayPerson, line: PayLine) =>
  person.lines[line.id]?.applies ?? line.for_everyone;

type Cell = string | number | null | undefined;
/** Opens in Excel. Text that Excel would run as a formula gets a ' in front. */
export const toCsv = (rows: Cell[][]) =>
  rows
    .map((row) =>
      row
        .map((cell) => {
          let text = String(cell ?? "");
          // Made by us: a long number that must stay text.
          if (/^="\d*"$/.test(text)) return `"${text.replaceAll('"', '""')}"`;
          if (/^\s*[=+\-@\t\r]/.test(text) && !/^-?\d+(\.\d+)?$/.test(text))
            text = `'${text}`;
          return /[",\r\n]/.test(text)
            ? `"${text.replaceAll('"', '""')}"`
            : text;
        })
        .join(","),
    )
    .join("\r\n");

const paise = (amount: string) => Math.round(Number(amount) * 100);

/** One row per person, one column per named addition or deduction. */
export function monthRows(slips: Slip[], t: (text: string) => string): Cell[][] {
  const columns = new Map<string, { title: string; direction: string; name: string }>();
  for (const direction of ["add", "deduct"])
    for (const slip of slips)
      for (const line of slip.lines)
        if (line.direction === direction)
          columns.set(`${direction}:${line.name}`, {
            direction,
            name: line.name,
            title: `${line.code ? t(line.name) : line.name} (${direction === "add" ? t("added") : t("deducted")})`,
          });
  return [
    [
      t("Name"),
      t("Username"),
      t("Days in the month"),
      t("Days on the payroll"),
      t("Paid leave days"),
      t("Unpaid leave days"),
      t("Absent shifts"),
      t("Half days"),
      t("Not marked"),
      t("Unpaid days"),
      t("Salary"),
      t("Cut for unpaid days"),
      ...[...columns.values()].map((column) => column.title),
      t("To pay"),
      t("Paid on"),
      t("Paid by"),
    ],
    ...slips.map((slip) => [
      slip.user.name,
      slip.user.username,
      slip.days.month,
      slip.days.employed,
      slip.days.paid_leave,
      slip.days.unpaid_leave,
      slip.days.absent,
      slip.days.half,
      slip.days.not_marked,
      slip.days.unpaid,
      slip.salary,
      slip.cut,
      ...[...columns.values()].map(({ direction, name }) =>
        (
          slip.lines
            .filter((line) => line.direction === direction && line.name === name)
            .reduce((sum, line) => sum + paise(line.amount), 0) / 100
        ).toFixed(2),
      ),
      slip.net,
      slip.paid_on ?? "",
      slip.paid_method ? t(METHODS[slip.paid_method]) : "",
    ]),
  ];
}

export function download(name: string, text: string, plain = false) {
  const url = URL.createObjectURL(
    // Excel needs the mark in front to read Hindi. Government websites reject it.
    new Blob(plain ? [text] : ["\ufeff", text], {
      type: plain ? "text/plain" : "text/csv;charset=utf-8",
    }),
  );
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  URL.revokeObjectURL(url);
}
