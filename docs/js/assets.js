// Ownership rates by asset, with the weighted / unweighted toggle.
import { C, rowChart, dataTable, interval } from "./charts.js";
import { pct, int } from "./format.js";

const NAMES = { weighted: "Weighted", unweighted: "Unweighted" };
const color = key => key === "stock" ? C.stock : key.endsWith("_stock") ? "#D3A17E" : C.slate2;

export default function assets({ asset_rates: data }) {
  const el = document.getElementById("chart-assets");
  const title = document.getElementById("assets-title"), note = document.getElementById("assets-note");
  const stock = data.assets.find(a => a.key === "stock"), insurance = data.assets[0];

  const options = view => {
    const other = view === "weighted" ? "unweighted" : "weighted";
    return {
      rows: data.assets.map(a => ({ key: a.key, label: a.label, n: a.n, value: a[view].rate, ...a[view],
        other: a[other].rate, color: color(a.key), strong: a.key === "stock" })),
      label: `${NAMES[view]} ownership rates. ` + data.assets.map(a => `${a.label} ${pct(a[view].rate)}`).join(", "),
      tip: d => `<b>${d.label}</b><dl><dt>${NAMES[view]}</dt><dd>${pct(d.value)}</dd><dt>${NAMES[other]}</dt><dd>${pct(d.other)}</dd>
        <dt>95% interval</dt><dd>${interval(d, pct)}</dd><dt>Households</dt><dd>${int(d.n)}</dd></dl>`,
    };
  };
  const say = view => {
    title.textContent = view === "weighted"
      ? `Life insurance reached ${pct(insurance.weighted.rate, 0)} of households. Stock reached ${pct(stock.weighted.rate)}.`
      : `Without weights, stock ownership looks like ${pct(stock.unweighted.rate)} instead of ${pct(stock.weighted.rate)}`;
    note.textContent = view === "weighted" ? ""
      : "This view counts every surveyed household equally. Because expensive homes were oversampled, it describes the sample and not the country. Weights give each household back its true share.";
  };

  const chart = rowChart(el, { mark: "bar", domain: [0, 85], ticks: [0, 20, 40, 60, 80], tick: d => `${d}%`, value: v => pct(v), ...options("weighted") });
  say("weighted");
  const toggle = document.getElementById("weight-toggle");
  toggle.querySelector("[value=weighted]").checked = true;
  toggle.addEventListener("change", e => { chart.update(options(e.target.value)); say(e.target.value); });

  dataTable(el.closest("figure"), ["Asset", "Weighted", "95% interval", "Unweighted", "Households"],
    data.assets.map(a => [a.label, pct(a.weighted.rate), interval(a.weighted, pct), pct(a.unweighted.rate), int(a.n)]));
}
