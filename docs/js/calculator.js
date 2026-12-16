// "Would you have owned stock in 1950?"
import { holes } from "./charts.js";
import { CPI } from "./config.js";
import { FIELDS, PLACE_LABELS, predict, formatChance, incomeAt, positionOf, encode, decode, describe } from "./model.js";

const START = { income: 6000, education: "College", age_group: "45-54", occupation_group: "Manager/official",
  place_size: "Metro central city", south: 0, owns_business: 0 };
const LABELS = { ...PLACE_LABELS, "None": "No schooling", "65+": "65 or older", "Manager/official": "Manager or official",
  "Clerical/sales": "Clerical or sales", "Skilled/semi-skilled": "Skilled or semi-skilled worker",
  "Unskilled/service": "Unskilled or service worker", "Housewife/student": "Housewife or student" };

export default function calculator({ model_coefficients: model }) {
  const $ = id => document.getElementById(`calc-${id}`);
  const form = $("form"), slider = $("income"), state = decode(location.search, model, START);
  for (const f of FIELDS) {
    $(f).innerHTML = Object.keys(model.categories[f]).map(c =>
      `<option value="${c}">${LABELS[c] ?? c.replace(/^(\d+)-/, "$1–")}</option>`).join("");
    $(f).value = state[f];
  }
  const syncRadios = () => ["south", "owns_business"].forEach(k => { form.elements[k].value = String(state[k]); });
  syncRadios();
  slider.value = positionOf(state.income);
  $("holes").insertAdjacentHTML("beforeend", "<p>Filled marks: stockholders out of 100 households like this one.</p>");

  function show() {
    const p = predict(model, state), n = Math.round(p * 100), dollars = `$${state.income.toLocaleString("en-US")}`;
    $("income-out").textContent = dollars;
    slider.setAttribute("aria-valuetext", dollars);
    $("number").textContent = formatChance(p);
    $("sentence").textContent = `${describe(state)}: ${p < 0.01 ? "less than a 1% chance" : `${formatChance(p)} chance`} of owning stock.`;
    holes($("holes"), { total: 100, filled: n, columns: 25, gap: 5, label: `About ${n} of 100 households like this one would own stock` });
    $("copied").textContent = "";
    if (CPI) {
      $("cpi").hidden = false;
      $("cpi").textContent = `About $${(Math.round(state.income * CPI.multiplier / 1000) * 1000).toLocaleString("en-US")} in ${CPI.year} dollars (${CPI.source}).`;
    }
  }

  form.addEventListener("input", ({ target: t }) => {
    if (t === slider) state.income = incomeAt(Number(slider.value));
    else if (t.type === "radio") state[t.name] = Number(t.value);
    else state[t.id.replace("calc-", "")] = t.value;
    if (t.value === "Self-employed business") { state.owns_business = 1; syncRadios(); }
    show();
    history.replaceState(null, "", `?${encode(state)}${location.hash}`);
  });
  form.addEventListener("submit", e => e.preventDefault());

  $("copy").addEventListener("click", async () => {
    const url = `${location.origin}${location.pathname}?${encode(state)}#calculator`;
    try {
      await navigator.clipboard.writeText(url);
      $("copied").textContent = "Link copied";
    } catch {
      $("copied").textContent = `Copy this link: ${url}`;
    }
  });
  show();
}
