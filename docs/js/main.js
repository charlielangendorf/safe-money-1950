import { numberFor } from "./format.js";
import punchcard from "./punchcard.js";
import assets from "./assets.js";
import income from "./income.js";
import explorer from "./explorer.js";
import education from "./education.js";
import kinds from "./kinds.js";
import calculator from "./calculator.js";
import race from "./race.js";
import { holes } from "./charts.js";

const FILES = ["asset_rates", "by_income_decile", "concentration", "explorer", "edu_by_income", "ame", "asset_college_effects",
  "stock_type_model", "college_business", "model_coefficients", "dollars", "race_counterfactual", "region", "war_bonds", "card_layout"];

// The data carries the same version as this script (see tools/stamp.mjs).
const version = new URL(import.meta.url).search;

async function load(name) {
  const res = await fetch(`data/${name}.json${version}`);
  if (!res.ok) throw new Error(`${name}.json: ${res.status}`);
  return [name, await res.json()];
}
const data = Object.fromEntries(await Promise.all(FILES.map(load)).catch(err => { window.chartsMissing(); throw err; }));
// Label widths are measured, so give the fonts a moment to arrive.
await Promise.race([document.fonts.ready, new Promise(done => setTimeout(done, 1200))]);

document.querySelectorAll("[data-num]").forEach(n => {
  try { n.textContent = numberFor(data, n.dataset.num); } catch (err) { console.error(err); }   // the page text already holds the number
});
// Each chapter punches its own quarter of a 40-column row.
function chapters() {
  document.querySelectorAll(".punch-row").forEach(el => {
    const n = Number(el.dataset.chapter);
    holes(el, { total: 40, columns: 40, filled: n * 10, from: (n - 1) * 10, step: 55, label: `Chapter ${n} of 4` });
  });
}
for (const section of [chapters, punchcard, assets, income, explorer, education, kinds, calculator, race]) {
  try { section(data); } catch (err) { console.error(err); }   // one broken chart must not take down the rest
}

window.chartsMissing();   // says so wherever a chart failed to draw

// Drawing the charts can move the page, so settle on the linked section again.
if (/^#[\w-]+$/.test(location.hash)) document.querySelector(location.hash)?.scrollIntoView({ behavior: "instant" });

// Mark the current chapter in the nav. Sections without a link of their own belong to the last one above.
const strip = document.querySelector(".bar-links"), links = [...strip.querySelectorAll("a")];
const home = new Map();
const spy = new IntersectionObserver(entries => entries.forEach(e => {
  if (!e.isIntersecting) return;
  for (const a of links) {
    const here = a.hash === home.get(e.target);
    a.toggleAttribute("aria-current", here);
    if (here) {
      a.setAttribute("aria-current", "true");
      strip.scrollTo({ left: a.offsetLeft - strip.offsetLeft - 40, behavior: "instant" });
    }
  }
}), { rootMargin: "-30% 0px -65% 0px" });
let current = "#top";
document.querySelectorAll("#top, .chapter, main section[id]").forEach(s => {
  if (s.id === "top" || links.some(a => a.hash === `#${s.id}`)) current = `#${s.id}`;
  home.set(s, current);
  spy.observe(s);
});
