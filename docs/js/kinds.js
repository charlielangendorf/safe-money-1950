// Public vs. private stock, the college x business grid, and the college effect by asset.
import { C, rowChart, dataTable, interval, withTip } from "./charts.js";
import { pct, pts, int } from "./format.js";
const d3 = window.d3;

export default function kinds({ stock_type_model: model, college_business: grid, asset_college_effects: assets, war_bonds: bonds }) {
  const times = v => `${v.toFixed(1)}×`;
  const el = document.getElementById("chart-kinds");
  const rows = [["college", "public", "College, public stock"], ["college", "private", "College, private stock"],
    ["business", "public", "Business owner, public stock"], ["business", "private", "Business owner, private stock"]].map(([predictor, stock, label]) => {
    const d = model.effects.find(e => e.stock === stock && e.predictor === predictor), clear = d.lo > 1;
    return { ...d, key: `${predictor} ${stock}`, label, value: d.ratio, color: clear ? C.stock : C.slate2, strong: clear };
  });
  rowChart(el, {
    mark: "dot", log: true, domain: [0.5, 6.5], ticks: [0.5, 1, 2, 4], zero: 1, tick: d => `${d}×`, value: times, rows,
    label: "Relative odds of ownership. " + rows.map(d => `${d.label} ${times(d.ratio)}`).join(", "),
    tip: d => `<b>${d.label}</b><dl><dt>Relative odds</dt><dd>${times(d.ratio)}</dd><dt>95% interval</dt><dd>${interval(d, times)}</dd></dl>${d.lo < 1 ? "No clear difference." : ""}`,
  });
  dataTable(el.closest("figure"), ["Comparison", "Relative odds", "95% interval"], rows.map(d => [d.label, times(d.ratio), interval(d, times)]));

  const box = document.getElementById("chart-grid"), shade = d3.scaleLinear([0, 32], ["#F7F3EA", "#CF9468"]);
  const get = (college, business) => grid.cells.find(c => c.college === college && c.business === business);
  const cells = [get(true, false), get(true, true), get(false, false), get(false, true)];
  const word = c => `${c.college ? "College" : "No college"}, ${c.business ? "owns a business" : "no business"}`;
  const html = c => `<div class="cell" tabindex="0" role="img" aria-label="${word(c)}: ${pct(c.rate)} own stock" style="background:${shade(c.rate)}"><b>${pct(c.rate)}</b></div>`;
  box.innerHTML = `<div class="two-by-two"><span></span><span class="head col">No business</span><span class="head col">Owns a business</span>
    <span class="head side">College</span>${html(cells[0])}${html(cells[1])}
    <span class="head side">No college</span>${html(cells[2])}${html(cells[3])}</div>`;
  withTip(d3.select(box).selectAll(".cell").data(cells), d => `<b>${word(d)}</b><dl><dt>Own stock</dt><dd>${pct(d.rate)}</dd>
    <dt>95% interval</dt><dd>${interval(d, pct)}</dd><dt>Households surveyed</dt><dd>${int(d.n)}</dd></dl>`);
  dataTable(box.parentElement, ["Household", "Own stock", "95% interval", "Households surveyed"],
    cells.map(c => [word(c), pct(c.rate), interval(c, pct), int(c.n)]));

  const be = document.getElementById("chart-bonds");
  const pairs = [["raw", "as surveyed"], ["adjusted", "all else equal"]].flatMap(([view, note]) =>
    [["with", "Bond owners"], ["without", "Everyone else"]].map(([k, name]) => ({ ...bonds[k][view], key: `${view} ${k}`,
      label: `${name}, ${note}`, value: bonds[k][view].est, strong: k === "with", color: k === "with" ? C.stock : C.slate2 })));
  rowChart(be, {
    mark: "bar", domain: [0, 20], ticks: [0, 5, 10, 15, 20], tick: d => `${d}%`, value: v => pct(v), rows: pairs,
    label: "Stock ownership. " + pairs.map(d => `${d.label} ${pct(d.est)}`).join(", "),
    tip: d => `<b>${d.label}</b><dl><dt>Own stock</dt><dd>${pct(d.est)}</dd><dt>95% interval</dt><dd>${interval(d, pct)}</dd></dl>`,
  });
  dataTable(be.closest("figure"), ["Household", "Own stock", "95% interval"], pairs.map(d => [d.label, pct(d.est), interval(d, pct)]));

  const ae = document.getElementById("chart-asset-effects");
  const effects = assets.effects.map(d => ({ ...d, value: d.est, color: d.key === "stock" ? C.stock : C.slate, strong: d.key === "stock" }));
  rowChart(ae, {
    mark: "dot", domain: [-6, 36], ticks: [0, 10, 20, 30], zero: 0, tick: d => d ? `+${d}` : "0", value: pts, rows: effects,
    label: "College difference by asset, in percentage points. " + effects.map(d => `${d.label} ${pts(d.est)}`).join(", "),
    tip: d => `<b>${d.label}</b><dl><dt>College difference</dt><dd>${pts(d.est)} pts</dd><dt>95% interval</dt><dd>${interval(d, pts)}</dd></dl>${d.lo < 0 ? "No clear difference." : ""}`,
  });
  dataTable(ae.closest("figure"), ["Asset", "Percentage points", "95% interval"], effects.map(d => [d.label, pts(d.est), interval(d, pts)]));
}
