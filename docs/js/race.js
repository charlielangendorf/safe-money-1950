// Observed vs. expected Black stockholders, and the South with and without savings.
import { C, rowChart, dataTable, interval, holes } from "./charts.js";
import { pct, pts } from "./format.js";

export default function race({ race_counterfactual: r, region }) {
  const box = document.getElementById("chart-race"), n = r.model_households, shown = Math.round(r.expected), one = v => v.toFixed(1);
  box.innerHTML = `<div><h4><b>${r.observed}</b> observed stockholders</h4><div></div></div>
    <div><h4><b>${one(r.expected)}</b> expected by the model</h4><div></div>
      <p>95% confidence interval: ${one(r.lo)} to ${one(r.hi)}. Drawn as ${shown} filled marks.</p></div>`;
  const [seen, expected] = box.querySelectorAll("h4 + div");
  holes(seen, { total: n, filled: r.observed, columns: 26, label: `${n} marks, none filled: no Black household in the sample owned stock` });
  holes(expected, { total: n, filled: shown, columns: 26, step: 200, label: `${n} marks, ${shown} filled: the model expected ${one(r.expected)} stockholders` });
  dataTable(box.closest("figure"), [`Of ${n} Black households`, "Stockholders", "95% interval"],
    [["Observed", r.observed, "n/a"], ["Expected by the model", one(r.expected), `${one(r.lo)} to ${one(r.hi)}`]]);

  const el = document.getElementById("chart-region");
  const rows = region.models.flatMap(m => [["non_south", "Elsewhere"], ["south", "South"]].map(([k, name]) => ({
    ...m[k], key: `${m.key} ${k}`, value: m[k].est, effect: m.effect, strong: k === "south", color: k === "south" ? C.stock : C.slate2,
    label: `${name}, ${m.key === "with" ? "counting savings" : "ignoring savings"}` })));
  rowChart(el, {
    mark: "bar", domain: [0, 12], ticks: [0, 4, 8, 12], tick: d => `${d}%`, value: v => pct(v), rows,
    label: "Predicted stock ownership. " + rows.map(d => `${d.label} ${pct(d.est)}`).join(", "),
    tip: d => `<b>${d.label}</b><dl><dt>Predicted</dt><dd>${pct(d.est)}</dd><dt>95% interval</dt><dd>${interval(d, pct)}</dd><dt>Southern gap</dt><dd>${pts(d.effect.est)} pts</dd></dl>`,
  });
  dataTable(el.closest("figure"), ["Model", "Elsewhere", "South", "Gap (points)", "95% interval"],
    region.models.map(m => [m.label, pct(m.non_south.est), pct(m.south.est), pts(m.effect.est), interval(m.effect, pts)]));
}
