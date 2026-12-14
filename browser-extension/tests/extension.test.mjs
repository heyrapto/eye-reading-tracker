import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { resolve } from "node:path";
import test from "node:test";
import * as esbuild from "esbuild";

const extRoot = resolve(import.meta.dirname, "..");

test("manifest.json follows minimal MV3 permissions", () => {
  const manifest = JSON.parse(readFileSync(resolve(extRoot, "manifest.json"), "utf8"));
  assert.equal(manifest.manifest_version, 3);
  assert.deepEqual(manifest.permissions.slice().sort(), ["activeTab", "scripting", "storage"]);
  assert.ok(!manifest.permissions.includes("<all_urls>"));
  assert.ok(!manifest.host_permissions.includes("<all_urls>"));
  assert.ok(manifest.host_permissions.every((h) => h.includes("127.0.0.1") || h.includes("localhost")));
});

test("dist build artifacts exist for MV3 loading", () => {
  for (const rel of ["dist/background.js", "dist/content.js", "dist/popup.js", "popup.html", "popup.css"]) {
    assert.ok(existsSync(resolve(extRoot, rel)), `Expected build artifact ${rel}`);
  }
});

test("Unicode word segmenter handles accents, apostrophes, and non-English scripts", async () => {
  const result = await esbuild.build({
    entryPoints: [resolve(extRoot, "src/extraction/word_segmenter.ts")],
    bundle: true,
    write: false,
    format: "esm",
    target: "node22",
  });
  const code = result.outputFiles[0].text;
  const mod = await import(`data:text/javascript;base64,${Buffer.from(code).toString("base64")}`);

  const enTokens = mod.segmentUnicodeWords("Don't skip café or naïve résumé!", "en");
  assert.deepEqual(
    enTokens.map((t) => t.text),
    ["Don't", "skip", "café", "or", "naïve", "résumé"],
  );
  assert.equal(enTokens[0].start, 0);
  assert.equal(enTokens[0].end, 5);

  const jpTokens = mod.segmentUnicodeWords("日本語のテスト", "ja");
  assert.ok(jpTokens.length >= 2);
});
