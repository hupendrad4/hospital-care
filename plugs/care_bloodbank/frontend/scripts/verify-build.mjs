// A bundler can exit cleanly and still emit a remote CARE cannot load.
import assert from "node:assert/strict";
import { access, readFile } from "node:fs/promises";

const assets = new URL("../dist/assets/", import.meta.url);
const entry = await readFile(new URL("remoteEntry.js", assets), "utf8");
assert(!entry.includes("__v__css__"), "Federation CSS reference not resolved");
assert(!entry.includes("${__federation_expose_"), "Exposed module not resolved");
const sheet = entry.match(/dynamicLoadingCss\(\[["']([^"']+\.css)["']/)?.[1];
assert(sheet, "The remote does not load its stylesheet");
const css = await readFile(new URL(sheet, assets), "utf8");
assert.match(css, /@layer components\.care-bloodbank\s*\{/);
assert.doesNotMatch(css, /@layer utilities\b/, "Would override CARE's own styles");
const manifest = entry.match(
  /__federation_import\(["']\.\/(__federation_expose_Manifest-[^"']+)["']\)/,
)?.[1];
assert(manifest, "The remote does not expose its manifest");
await access(new URL(manifest, assets));
await access(new URL("../locale/en.json", assets));
process.stdout.write("Federation remote verified\n");
