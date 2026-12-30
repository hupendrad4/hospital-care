import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";

// Vite 8's minifier can break originjs's CSS and module placeholders, so a
// successful bundler exit alone does not guarantee a loadable remote.
const output = new URL("../dist/", import.meta.url);
const read = (path) => readFile(new URL(path, output), "utf8");

const entry = await read("assets/remoteEntry.js");
assert(!entry.includes("__v__css__"), "CSS placeholder was not resolved");
assert(!entry.includes("${__federation_expose_"), "Module was not resolved");
const sheet = entry.match(/dynamicLoadingCss\(\[["']([^"']+\.css)["']/)?.[1];
assert(sheet, "Missing emitted stylesheet");
const css = await read(`assets/${sheet}`);
assert.match(css, /@layer components\.care-insurance\s*\{/);
assert.doesNotMatch(css, /@layer utilities\b/);
assert.match(css, /\.divide-y\b/, "Tailwind did not scan the feature files");

const manifest = entry.match(
  /__federation_import\(["'](\.\/__federation_expose_Manifest-[^"']+)["']\)/,
)?.[1];
assert(manifest, "Remote must resolve its manifest");
const code = await read(`assets/${manifest.slice(2)}`);
for (const shared of ["react", "@tanstack/react-router", "sonner"])
  assert(
    code.includes(`importShared('${shared}')`) ||
      code.includes(`importShared("${shared}")`),
    `${shared} must come from the host`,
  );
for (const notice of ["LICENSE", "NOTICE", "CARE-UI-LICENSE"])
  assert.equal(
    await read(notice),
    await readFile(new URL(`../${notice}`, import.meta.url), "utf8"),
  );
process.stdout.write("Federation remote: CSS, modules and notices resolved\n");
