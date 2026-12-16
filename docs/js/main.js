import { numberFor } from "./format.js";
import punchcard from "./punchcard.js";
import assets from "./assets.js";
import income from "./income.js";
import explorer from "./explorer.js";
import education from "./education.js";
import kinds from "./kinds.js";
import calculator from "./calculator.js";
import race from "./race.js";

const FILES = ["asset_rates", "by_income_decile", "concentration", "explorer", "edu_by_income", "ame", "asset_college_effects",
  "stock_type_model", "college_business", "model_coefficients", "race_counterfactual", "region", "war_bonds", "card_layout"];

async function load(name) {
  const res = await fetch(`data/${name}.json`);
  if (!res.ok) throw new Error(`${name}.json: ${res.status}`);
  return [name, await res.json()];
}
const data = Object.fromEntries(await Promise.all(FILES.map(load)));
// Label widths are measured, so give the fonts a moment to arrive.
await Promise.race([document.fonts.ready, new Promise(done => setTimeout(done, 1200))]);

document.querySelectorAll("[data-num]").forEach(n => { n.textContent = numberFor(data, n.dataset.num); });
for (const section of [punchcard, assets, income, explorer, education, kinds, calculator, race]) {
  try { section(data); } catch (err) { console.error(err); }   // one broken chart must not take down the rest
}

// Drawing the charts can move the page, so settle on the linked section again.
if (/^#[\w-]+$/.test(location.hash)) document.querySelector(location.hash)?.scrollIntoView({ behavior: "instant" });

// Mark the current section in the nav.
const strip = document.querySelector(".bar-links"), links = [...strip.querySelectorAll("a")];
const spy = new IntersectionObserver(entries => entries.forEach(e => {
  if (!e.isIntersecting) return;
  for (const a of links) {
    const here = a.hash === `#${e.target.id}`;
    a.toggleAttribute("aria-current", here);
    if (here) {
      a.setAttribute("aria-current", "true");
      strip.scrollTo({ left: a.offsetLeft - strip.offsetLeft - 40, behavior: "instant" });
    }
  }
}), { rootMargin: "-30% 0px -65% 0px" });
document.querySelectorAll("#top, main section[id]").forEach(s => spy.observe(s));
