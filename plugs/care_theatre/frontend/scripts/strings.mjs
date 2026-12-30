// Collects t("...") strings into src/locale/en.json (key = English text).
import { globSync, readFileSync, writeFileSync } from "node:fs";

const root = new URL("..", import.meta.url).pathname;
export function collect() {
  const found = new Set();
  for (const file of globSync("src/**/*.{ts,tsx}", { cwd: root })) {
    if (file.includes("components/ui/")) continue;
    const source = readFileSync(root + file, "utf8");
    for (const [, text] of source.matchAll(/\b(?:t|label)\(\s*"((?:[^"\\]|\\.)*)"/g))
      found.add(JSON.parse(`"${text}"`));
  }
  return {
    // CARE builds an encounter tab's label from this key.
    ENCOUNTER_TAB__theatre: "Theatre",
    ...Object.fromEntries([...found].sort().map((text) => [text, text])),
  };
}
if (process.argv.includes("--write"))
  writeFileSync(
    root + "src/locale/en.json",
    JSON.stringify(collect(), null, 2) + "\n",
  );
