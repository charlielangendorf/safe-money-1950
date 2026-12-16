// "Would you have owned stock in 1950?"
import { holes } from "./charts.js";
import { usd } from "./format.js";
import { FIELDS, TYPICAL, OWNER_JOB, labelOf, predict, range, setJob, formatChance, incomeAt, positionOf, encode, decode, describe } from "./model.js";

export default function calculator({ model_coefficients: model, dollars: money }) {
  const $ = id => document.getElementById(`calc-${id}`);
  const form = $("form"), slider = $("income");
  let state = decode(location.search, model, TYPICAL), byJob = state.occupation_group === OWNER_JOB;
  for (const f of FIELDS) {
    $(f).innerHTML = Object.keys(model.categories[f]).map(c =>
      `<option value="${c}">${labelOf(c)}</option>`).join("");
    $(f).value = state[f];
  }
  const syncRadios = () => ["south", "owns_business"].forEach(k => { form.elements[k].value = String(state[k]); });
  syncRadios();
  slider.value = positionOf(state.income);
  $("holes").insertAdjacentHTML("beforeend", "<p>Filled marks: stockholders out of 100 households like this one.</p>");

  function show() {
    const p = predict(model, state), n = Math.round(p * 100), dollars = usd(state.income);
    const [lo, hi] = range(model, state).map(formatChance);
    $("income-out").textContent = dollars;
    slider.setAttribute("aria-valuetext", dollars);
    $("number").textContent = formatChance(p);
    $("sentence").textContent = `${describe(state)}: ${p < 0.01 ? "less than a 1% chance" : `${formatChance(p)} chance`} of owning stock.`;
    $("range").textContent = `95% range: ${lo} to ${hi}. The wider the range, the rougher the estimate.`;
    holes($("holes"), { total: 100, filled: n, columns: 25, gap: 5, label: `About ${n} of 100 households like this one would own stock` });
    $("copied").textContent = "";
    $("cpi").textContent = `About ${usd(Math.round(state.income * money.multiplier / 1000) * 1000)} in ${money.year} dollars. The median was ${usd(money.median_income)}.`;
  }

  form.addEventListener("input", ({ target: t }) => {
    if (t === slider) state.income = incomeAt(Number(slider.value));
    else if (t.type === "radio") {
      state[t.name] = Number(t.value);
      if (t.name === "owns_business") byJob = false;
    } else if (t.id === "calc-occupation_group") {
      [state, byJob] = setJob(state, t.value, byJob);
      syncRadios();
    } else state[t.id.replace("calc-", "")] = t.value;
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
