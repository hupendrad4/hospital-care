// Collects every t("...") string and label into src/locale/en.json.
// `node scripts/locale.mjs --check` fails when the file is out of date.
import { readdir, readFile, writeFile } from "node:fs/promises";

const root = new URL("../src/", import.meta.url);
const target = new URL("locale/en.json", root);
const keys = new Set();

const labels = await readFile(new URL("lib/labels.ts", root), "utf8");
for (const [, text] of labels.matchAll(/^ {2}\w+: "([^"]+)",$/gm))
  keys.add(text);
const sentence = (value) => {
  const text = value.replaceAll("_", " ");
  return text[0].toUpperCase() + text.slice(1);
};
const named = new Set(
  [...labels.matchAll(/^ {2}(\w+): "/gm)].map(([, key]) => key),
);
const constants = await readFile(new URL("api/types.ts", root), "utf8");
for (const [, value] of `${labels}\n${constants}\n"active" "inactive"`.matchAll(
  /"([a-z_]+)"/g,
))
  if (!named.has(value)) keys.add(sentence(value));

for (const name of await readdir(root, { recursive: true })) {
  if (!name.endsWith(".tsx") || name.includes("components/ui/")) continue;
  const code = await readFile(new URL(name, root), "utf8");
  for (const [, text] of code.matchAll(/\bt\(\s*"([^"]+)"/g)) keys.add(text);
}

const bundle = Object.fromEntries([...keys].sort().map((key) => [key, key]));
bundle.ENCOUNTER_TAB__insurance = "Insurance";
const text = `${JSON.stringify(bundle, null, 2)}\n`;
if (process.argv.includes("--check")) {
  if ((await readFile(target, "utf8")) !== text) {
    console.error("src/locale/en.json is out of date. Run npm run locale.");
    process.exit(1);
  }
} else await writeFile(target, text);
