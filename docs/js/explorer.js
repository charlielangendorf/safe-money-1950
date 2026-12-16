// Stock ownership by any characteristic, within any income band. Lookups only.
import { C, rowChart, dataTable, interval } from "./charts.js";
import { pct, int } from "./format.js";
import { labelOf } from "./model.js";

const SMALL = 30;   // fewer surveyed households than this gets a hollow dot

export default function explorer({ explorer: data }) {
  const el = document.getElementById("chart-explorer"), title = document.getElementById("explorer-title");
  const select = document.getElementById("explorer-group"), bandBox = document.getElementById("explorer-band");
  const all = data.bands[0], state = { group: data.groups[0], band: all };
  select.innerHTML = data.groups.map(g => `<option value="${g.key}">${g.label}</option>`).join("");
  bandBox.innerHTML = data.bands.map((b, i) =>
    `<label><input type="radio" name="band" value="${i}"${i ? "" : " checked"}><span>${labelOf(b)}</span></label>`).join("");

  const options = () => {
    const { group, band } = state, overall = data.overall[band], cells = group.cells[band];
    const shown = cells.filter(c => !c.suppressed).sort((a, b) => b.rate - a.rate);
    const rows = [...shown, ...cells.filter(c => c.suppressed)].map(c => ({
      ...c, key: `${group.key}:${c.category}`, label: labelOf(c.category), value: c.rate, color: C.stock, hollow: c.n < SMALL }));
    const top = Math.max(overall.rate, ...shown.map(c => c.hi ?? c.rate)), max = [20, 40, 60, 80, 100].find(m => top <= m);
    const where = band === all ? "" : `, ${labelOf(band)} income`;
    const ends = [shown[0], shown.at(-1)];
    title.textContent = ends.some(c => c.n < SMALL) ? `Stock ownership by ${group.label.toLowerCase()}${where}`
      : `${group.label}${where}: highest for \u201c${labelOf(ends[0].category)}\u201d (${pct(ends[0].rate)}), lowest for \u201c${labelOf(ends[1].category)}\u201d (${pct(ends[1].rate)})`;
    dataTable(el.closest("figure"), [group.label, "Own stock", "95% interval", "Households surveyed"], rows.map(c =>
      c.suppressed ? [c.label, "too few households", "", `under ${data.min_cell}`] : [c.label, pct(c.rate), interval(c, pct), int(c.n)]));
    return {
      rows, domain: [0, max], ticks: [0, 1, 2, 3, 4].map(i => i * max / 4),
      ref: { value: overall.rate, label: `${band === all ? "All households" : "Everyone in this band"}: ${pct(overall.rate)}` },
      label: `Stock ownership by ${group.label.toLowerCase()}${where}. ` + rows.map(c => `${c.label} ${c.suppressed ? "too few households" : pct(c.rate)}`).join(", "),
    };
  };
  const tip = d => d.suppressed
    ? `<b>${d.label}</b>Fewer than ${data.min_cell} households surveyed, so the rate is withheld.`
    : `<b>${d.label}</b><dl><dt>Own stock</dt><dd>${pct(d.rate)}</dd><dt>95% interval</dt><dd>${interval(d, pct)}</dd>
       <dt>Households surveyed</dt><dd>${int(d.n)}</dd></dl>${d.n < SMALL ? "Small group: a rough estimate." : ""}`;

  const chart = rowChart(el, { mark: "dot", tick: d => `${d}%`, value: v => pct(v), tip, ...options() });
  select.addEventListener("change", () => { state.group = data.groups.find(g => g.key === select.value); chart.update(options()); });
  bandBox.addEventListener("change", e => { state.band = data.bands[e.target.value]; chart.update(options()); });
}
