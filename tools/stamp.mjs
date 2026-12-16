// node tools/stamp.mjs
// Run before publishing. Puts a version, made from the contents of the scripts, styles and
// data, on every file address in index.html, so a browser never mixes a new page with old files.
import { createHash } from "node:crypto";
import { readFileSync, readdirSync, writeFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

const docs = new URL("../docs/", import.meta.url);
const list = dir => readdirSync(new URL(dir, docs)).filter(f => /\.(js|css|json)$/.test(f)).sort().map(f => dir + f);

export function stamped(html) {
  const hash = createHash("sha256");
  for (const f of [...list("css/"), ...list("data/"), ...list("js/")]) hash.update(f).update(readFileSync(new URL(f, docs)));
  const v = hash.digest("hex").slice(0, 8);
  const imports = Object.fromEntries(list("js/").map(f => [`./${f}`, `./${f}?v=${v}`]));
  return html
    .replace(/<script type="importmap">[^]*?<\/script>/, `<script type="importmap">${JSON.stringify({ imports })}</script>`)
    .replace(/(href="css\/style\.css|src="js\/main\.js)(\?v=\w+)?"/g, `$1?v=${v}"`);
}

if (import.meta.url === pathToFileURL(process.argv[1] ?? "").href) {
  const page = new URL("index.html", docs);
  writeFileSync(page, stamped(readFileSync(page, "utf8")));
}
