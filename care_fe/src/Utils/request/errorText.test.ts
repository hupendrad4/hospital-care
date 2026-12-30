import i18n from "i18next";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const words = (language: string) =>
  JSON.parse(
    readFileSync(
      new URL(`../../../public/locale/${language}.json`, import.meta.url),
      "utf8",
    ),
  ) as Record<string, string>;
const en = words("en");
await i18n.init({ lng: "en", resources: { en: { translation: en } } });
Object.assign(globalThis, { window: {} });
const { errorText } = await import("./errorText");

const cases: [string, number | undefined, unknown, string][] = [
  ["no internet", undefined, undefined, en.error_no_connection],
  ["server restarting", 502, "<html>Bad gateway</html>", en.error_server_away],
  ["server fault", 500, { detail: "KeyError" }, en.error_server],
  ["signed out", 401, { detail: "Given token not valid" }, en.error_signed_out],
  ["wrong password", 401, { detail: "Wrong password" }, "Wrong password"],
  [
    "no right",
    403,
    { detail: "User cannot access patient" },
    en.error_no_permission,
  ],
  [
    "right, with a reason",
    403,
    { detail: "Another person must approve this" },
    "Another person must approve this",
  ],
  [
    "missing record",
    404,
    {
      errors: [
        {
          type: "object_not_found",
          msg: "No Patient matches the given query.",
        },
      ],
    },
    en.error_record_not_found,
  ],
  [
    "busy",
    423,
    { detail: "The resource you are trying to access is locked" },
    en.error_busy,
  ],
  [
    "written for people",
    400,
    { errors: [{ type: "validation_error", msg: "Bed is taken" }] },
    "Bed is taken",
  ],
  [
    "our own check",
    400,
    {
      errors: [
        {
          type: "value_error",
          loc: ["body"],
          msg: "Value error, Pick a later date",
        },
      ],
    },
    `${en.body ?? "Body"}: Pick a later date`,
  ],
  [
    "empty box",
    400,
    { errors: [{ type: "missing", loc: ["bed_no"], msg: "Field required" }] },
    `Bed no: ${en.error_field_missing}`,
  ],
  [
    "bad choice",
    400,
    {
      errors: [
        { type: "enum", loc: ["bed_no"], msg: "Input should be 'a' or 'b'" },
      ],
    },
    `Bed no: ${en.error_field_wrong}`,
  ],
  ["form fields", 400, { name: ["Already used"] }, "Already used"],
  ["nothing said", 400, null, en.something_went_wrong],
];
for (const [name, status, body, expected] of cases) {
  test(name, () => assert.equal(errorText(status, body), expected));
}

test("every message exists in Hindi and Marathi", () => {
  const keys = Object.keys(en).filter((key) =>
    /^error_(no_connection|server|signed|no_permission|record|busy|too_many|field_(missing|wrong))/.test(
      key,
    ),
  );
  keys.push(
    "404_message",
    "could_not_load_page",
    "no_connection",
    "no_access",
    "record_not_found",
    "go_to_home",
    "something_went_wrong",
  );
  for (const language of ["hi", "mr"]) {
    const other = words(language);
    for (const key of keys) assert.ok(other[key], `${language} ${key}`);
  }
});
