// Ownership by income tenth (line chart) and the concentration index.
import { C, responsive, rowChart, dataTable, interval, showTip, hideTip, textWidth } from "./charts.js";
import { pct } from "./format.js";
const d3 = window.d3;

const STYLE = {
  stock: { color: C.stock, dash: "none", width: 3.5 },
  life_insurance: { color: C.slate, dash: "1 5", width: 2.5, cap: "round" },
  checking: { color: C.slate, dash: "9 4 2 4", width: 2 },
  war_bonds: { color: C.slate, dash: "7 5", width: 2 },
  savings: { color: C.slate, dash: "none", width: 2 },
};
const ordinal = n => n === 1 ? "Lowest" : n === 10 ? "Highest" : `${n}${["th", "st", "nd", "rd"][n] ?? "th"}`;

export default function income({ by_income_decile: data, concentration }) {
  const el = document.getElementById("chart-income"), chips = document.getElementById("income-chips");
  const first = data.deciles[0].rates, last = data.deciles[9].rates;
  const order = [...data.assets].sort((a, b) => last[b.key].rate - last[a.key].rate);
  let active = "stock", svg;

  chips.innerHTML = order.map(({ key, label }) => {
    const s = STYLE[key];
    return `<button type="button" data-key="${key}" aria-pressed="${key === active}"><svg viewBox="0 0 22 8" aria-hidden="true">
      <path d="M1 4H21" fill="none" stroke="${s.color}" stroke-width="${s.width}" stroke-dasharray="${s.dash}" stroke-linecap="${s.cap ?? "butt"}"/></svg>${label}</button>`;
  }).join("");
  const pick = key => {
    active = key;
    chips.querySelectorAll("button").forEach(b => b.setAttribute("aria-pressed", b.dataset.key === key));
    paint();
  };
  chips.addEventListener("click", e => { const b = e.target.closest("button"); if (b) pick(b.dataset.key); });

  // Stock keeps its copper in every state. The picked line gets the weight and the dots.
  function paint() {
    svg.selectAll(".series").attr("opacity", d => d.key === active || d.key === "stock" ? 1 : active === "stock" ? 0.85 : 0.4)
      .select("path").attr("stroke-width", d => d.key === active ? 3.5 : STYLE[d.key].width);
    svg.selectAll(".dots").attr("display", d => d.key === active ? null : "none");
    svg.selectAll(".end").classed("accent", d => d.key === active);
  }
  const tip = d => `<b>${ordinal(d.decile)} income tenth</b><span class="num">${d.income}</span><dl>${order.map(a =>
    `<dt class="${a.key === active ? "on" : ""}">${a.label}</dt><dd class="${a.key === active ? "on" : ""}">${pct(d.rates[a.key].rate)}</dd>`).join("")}</dl>`;

  responsive(el, width => {
    el.innerHTML = "";
    const narrow = width < 520, H = narrow ? 380 : 440;
    el.style.minHeight = `${H}px`;
    const m = { top: 12, bottom: 48, left: 42, right: narrow ? 12 : Math.ceil(textWidth("Checking accounts", "700 15px 'Source Serif 4', serif")) + 16 };
    const x = d3.scaleLinear([1, 10], [m.left + 8, width - m.right - 4]), y = d3.scaleLinear([0, 100], [H - m.bottom, m.top]);
    const ticks = [0, 20, 40, 60, 80, 100], step = x(2) - x(1);
    svg = d3.select(el).append("svg").attr("viewBox", `0 0 ${width} ${H}`).attr("height", H).attr("role", "group")
      .attr("aria-label", `Ownership by income tenth. Stock rises from ${pct(first.stock.rate)} in the lowest tenth to ${pct(last.stock.rate)} in the highest. Life insurance rises from ${pct(first.life_insurance.rate)} to ${pct(last.life_insurance.rate)}.`);

    svg.append("g").attr("class", "grid").selectAll("line").data(ticks).join("line")
      .attr("x1", m.left).attr("x2", width - m.right).attr("y1", y).attr("y2", y);
    const axis = svg.append("g").attr("class", "tick");
    axis.selectAll(".y").data(ticks).join("text").attr("x", m.left - 8).attr("y", y).attr("dy", ".35em").attr("text-anchor", "end").text(d => `${d}%`);
    axis.selectAll(".x").data(d3.range(1, 11)).join("text").attr("x", x).attr("y", H - m.bottom + 18).attr("text-anchor", "middle").text(d => d);
    svg.append("text").attr("class", "small").attr("x", m.left).attr("y", H - 8).text("Lowest income tenth");
    svg.append("text").attr("class", "small").attr("x", width - m.right).attr("y", H - 8).attr("text-anchor", "end").text("Highest");
    const guide = svg.append("line").attr("y1", m.top).attr("y2", H - m.bottom).attr("stroke", "#5B554C").attr("display", "none");

    const drawn = [...data.assets].sort((a, b) => (a.key === "stock") - (b.key === "stock"));   // stock on top
    const series = svg.append("g").attr("class", "wipe").selectAll("g").data(drawn).join("g").attr("class", "series");
    series.append("path").attr("fill", "none").attr("stroke-linejoin", "round")
      .attr("d", a => d3.line(d => x(d.decile), d => y(d.rates[a.key].rate))(data.deciles))
      .attr("stroke", a => STYLE[a.key].color).attr("stroke-dasharray", a => STYLE[a.key].dash).attr("stroke-linecap", a => STYLE[a.key].cap ?? "butt");
    series.append("g").attr("class", "dots").selectAll("circle").data(a => data.deciles.map(d => ({ d, key: a.key }))).join("circle")
      .attr("cx", p => x(p.d.decile)).attr("cy", p => y(p.d.rates[p.key].rate)).attr("r", 4.5)
      .attr("fill", p => STYLE[p.key].color).attr("stroke", "#F7F3EA").attr("stroke-width", 2);
    if (!narrow) {
      series.append("text").attr("class", "end").attr("dy", ".35em").attr("x", width - m.right + 8)
        .attr("y", a => y(last[a.key].rate)).style("cursor", "pointer").text(a => a.label).on("click", (e, a) => pick(a.key));
    }

    const point = (d, px, py) => { guide.attr("display", null).attr("x1", x(d.decile)).attr("x2", x(d.decile)); showTip(tip(d), px, py); };
    const clear = () => { guide.attr("display", "none"); hideTip(); };
    svg.append("g").selectAll("rect").data(data.deciles).join("rect").attr("class", "hit").attr("tabindex", 0).attr("role", "img")
      .attr("x", d => x(d.decile) - step / 2).attr("y", m.top).attr("width", step).attr("height", H - m.top - m.bottom)
      .attr("aria-label", d => `${ordinal(d.decile)} income tenth, ${d.income}: ${order.map(a => `${a.label} ${pct(d.rates[a.key].rate)}`).join(", ")}`)
      .on("pointermove pointerdown", (e, d) => point(d, e.clientX, e.clientY))
      .on("pointerleave", e => { if (e.pointerType === "mouse") clear(); })
      .on("focus", (e, d) => {
        if (!e.currentTarget.matches(":focus-visible")) return;
        const b = e.currentTarget.getBoundingClientRect();
        point(d, b.left + b.width / 2, b.top + 40);
      })
      .on("blur", clear);
    paint();
  });
  dataTable(el.closest("figure"), ["Income tenth", "1949 income", ...order.map(a => a.label)],
    data.deciles.map(d => [d.decile, d.income, ...order.map(a => pct(d.rates[a.key].rate))]));

  const ci = document.getElementById("chart-concentration"), two = v => v.toFixed(2), list = concentration.assets;
  rowChart(ci, {
    mark: "bar", domain: [0, 0.5], ticks: [0, 0.2, 0.4], tick: d => String(d), value: two,
    rows: list.map(a => ({ ...a, value: a.index, color: a.key === "stock" ? C.stock : C.slate2, strong: a.key === "stock" })),
    label: "Concentration index. " + list.map(a => `${a.label} ${two(a.index)}`).join(", "),
    tip: d => `<b>${d.label}</b><dl><dt>Index</dt><dd>${two(d.value)}</dd><dt>95% interval</dt><dd>${interval(d, two)}</dd></dl>`,
  });
  dataTable(ci.closest("figure"), ["Asset", "Index", "95% interval"], list.map(a => [a.label, two(a.index), interval(a, two)]));
}
