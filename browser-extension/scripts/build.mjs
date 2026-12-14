import * as esbuild from "esbuild";
import { copyFileSync, mkdirSync } from "node:fs";
import { resolve } from "node:path";

const root = resolve(import.meta.dirname, "..");
const dist = resolve(root, "dist");
mkdirSync(dist, { recursive: true });

await esbuild.build({
  entryPoints: {
    background: resolve(root, "src/background/service_worker.ts"),
    content: resolve(root, "src/content/index.ts"),
    popup: resolve(root, "src/popup/popup.ts"),
  },
  outdir: dist,
  bundle: true,
  format: "esm",
  target: "chrome120",
  sourcemap: false,
  logLevel: "info",
});

// Ensure popup.html and popup.css are ready alongside dist/ when loading unpacked extension
copyFileSync(resolve(root, "src/popup/popup.html"), resolve(root, "popup.html"));
copyFileSync(resolve(root, "src/popup/popup.css"), resolve(root, "popup.css"));
