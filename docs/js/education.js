// Figure 3 (education within income bands) and Table 1 (average marginal effects).
import { C, rowChart, dataTable, interval } from "./charts.js";
import { pct, pts, int } from "./format.js";

const COLORS = { "College": C.stock, "High school": C.slate2, "Below high school": C.slate3 };

export default function education({ edu_by_income: data, ame }) {
  const box = document.getElementById("chart-edu-income");
  for (const { band: name, cells } of data.bands) {
    const band = name.replace("-", "–"), panel = document.createElement("div");
    panel.className = "panel";
    panel.innerHTML = `<h4>${band}</h4><div class="chart"></div>`;
    box.append(panel);
    rowChart(panel.lastElementChild, {
      mark: "bar", domain: [0, 60], ticks: [0, 20, 40, 60], tick: d => `${d}%`, value: v => pct(v),
      rows: cells.map(c => ({ ...c, key: c.education, label: c.education, value: c.rate, color: COLORS[c.education], strong: c.education === "College" })),
      label: `Income ${band}. ` + cells.map(c => `${c.education} ${pct(c.rate)}`).join(", "),
      tip: d => `<b>${d.label}, ${band}</b><dl><dt>Own stock</dt><dd>${pct(d.rate)}</dd><dt>95% interval</dt><dd>${interval(d, pct)}</dd><dt>Households surveyed</dt><dd>${int(d.n)}</dd></dl>`,
    });
  }
  dataTable(box.closest("figure"), ["Income", "Education", "Own stock", "95% interval", "Households surveyed"],
    data.bands.flatMap(b => b.cells.map(c => [b.band, c.education, pct(c.rate), interval(c, pct), int(c.n)])));

  // Table 1 of the history paper, with income shown as a doubling
  const find = (variable, category = null) => ame.effects.find(e => e.variable === variable && e.category === category);
  const size = e => `${Math.abs(e.est).toFixed(1)} points ${e.est > 0 ? "more" : "less"} likely to own stock`;
  const same = "with the same income, age, job and region";
  const rows = [
    { key: "income", label: "Doubling income", ...ame.doubling_income, read: e => `A household with twice the income of an otherwise similar one was ${size(e)}.` },
    { key: "college", label: "College", ...find("education", "College"), read: e => `College-educated heads were ${size(e)} than high-school graduates ${same}.` },
    { key: "business", label: "Owns a business", ...find("owns_business"), read: e => `Business owners were ${size(e)} than similar non-owners, but the interval includes zero, so there is no clear difference.` },
    { key: "grammar", label: "Grammar school", ...find("education", "Grammar school"), read: e => `Heads who stopped at grammar school were ${size(e)} than high-school graduates ${same}.` },
    { key: "south", label: "Lives in the South", ...find("south"), read: e => `Southern households were ${size(e)} than similar households elsewhere.` },
    { key: "none", label: "No schooling", ...find("education", "None"), read: e => `Heads with no formal schooling were ${size(e)} than high-school graduates ${same}.` },
  ].map(d => ({ ...d, value: d.est, color: C.slate, strong: d.key === "college" }));
  const el = document.getElementById("chart-ame"), reading = document.getElementById("ame-reading");
  reading.textContent = rows[1].read(rows[1]);
  rowChart(el, {
    mark: "dot", domain: [-12, 12], ticks: [-10, -5, 0, 5, 10], zero: 0, value: pts, rows, picked: "college",
    tick: d => d ? `${d < 0 ? "−" : "+"}${Math.abs(d)}` : "0",
    label: "Average marginal effects in percentage points. " + rows.map(d => `${d.label} ${pts(d.est)}`).join(", "),
    onPick: d => { reading.textContent = d.read(d); },
  });
  dataTable(el.closest("figure"), ["Characteristic", "Percentage points", "95% interval"], rows.map(d => [d.label, pts(d.est), interval(d, pts)]));
}
