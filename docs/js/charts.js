// Shared chart pieces: reveal on scroll, tooltips, data tables, and the row chart
// (bars or dots with confidence intervals) that most figures use.
const d3 = window.d3;
export const C = { stock: "#B66A36", slate: "#54758A", slate2: "#8596A3", slate3: "#A9B4BC" };
const PAPER = "#F7F3EA";
const SERIF = "'Source Serif 4', Georgia, serif";
const still = matchMedia("(prefers-reduced-motion: reduce)").matches;

/* ---------- reveal a chart once, the first time it is seen ---------- */
const seen = still ? null : new IntersectionObserver(entries => entries.forEach(e => {
  if (e.isIntersecting) { e.target.classList.remove("pre"); seen.unobserve(e.target); }
}), { threshold: 0.2 });

export function reveal(el) {
  if (!seen || el.getBoundingClientRect().top < innerHeight) return;
  el.classList.add("pre");
  seen.observe(el);
}

// Draw now, again whenever the width changes, and narrower for paper so the labels stay readable.
const PAPER_WIDTH = 640;
export function responsive(el, draw) {
  let width = 0;
  const check = w => { if (w && w !== width) { width = w; draw(w); } };
  check(Math.floor(el.clientWidth));
  new ResizeObserver(([entry]) => check(Math.floor(entry.contentRect.width))).observe(el);
  addEventListener("beforeprint", () => {
    const room = el.closest(".panels") ? PAPER_WIDTH / 2 - 20 : PAPER_WIDTH;   // panels print two across
    if (width > room) draw(room);
  });
  addEventListener("afterprint", () => { if (width) draw(width); });
  reveal(el);
}

/* ---------- tooltip: mouse, touch and keyboard ---------- */
const tip = document.getElementById("tip");
export const hideTip = () => { tip.hidden = true; };
export function showTip(html, x, y) {
  tip.innerHTML = html;
  tip.hidden = false;
  const b = tip.getBoundingClientRect();
  tip.style.left = `${Math.max(8, Math.min(innerWidth - b.width - 8, x - b.width / 2))}px`;
  tip.style.top = `${y - b.height - 14 < 8 ? y + 20 : y - b.height - 14}px`;
}
export function withTip(sel, html) {
  sel.on("pointermove.tip pointerdown.tip", (e, d) => showTip(html(d), e.clientX, e.clientY))
    .on("pointerleave.tip", e => { if (e.pointerType === "mouse") hideTip(); })
    .on("focus.tip", (e, d) => {
      if (!e.currentTarget.matches(":focus-visible")) return;
      const b = e.currentTarget.getBoundingClientRect();
      showTip(html(d), b.left + b.width / 2, b.top + 6);
    })
    .on("blur.tip", hideTip);
}
addEventListener("scroll", hideTip, { passive: true });
addEventListener("keydown", e => { if (e.key === "Escape") hideTip(); });
addEventListener("pointerdown", e => { if (!e.target.closest?.(".chart, .cell")) hideTip(); });

/* ---------- "view as a table" under every chart ---------- */
export function dataTable(figure, columns, rows) {
  let box = figure.querySelector(":scope > details.data");
  if (!box) {
    box = document.createElement("details");
    box.className = "data";
    box.innerHTML = `<summary>View the numbers as a table</summary>
      <div class="scroll" tabindex="0" role="region" aria-label="Data table"></div>`;
    figure.insertBefore(box, figure.querySelector(":scope > .more"));
  }
  const cell = (v, i) => i ? `<td>${v}</td>` : `<th scope="row">${v}</th>`;
  box.querySelector(".scroll").innerHTML = `<table>
    <thead><tr>${columns.map(c => `<th scope="col">${c}</th>`).join("")}</tr></thead>
    <tbody>${rows.map(r => `<tr>${r.map(cell).join("")}</tr>`).join("")}</tbody></table>`;
}
export const interval = (d, f) => d.lo == null ? "n/a" : `${f(d.lo)} to ${f(d.hi)}`;

const pen = document.createElement("canvas").getContext("2d");
export function textWidth(text, font = `15px ${SERIF}`) {
  pen.font = font;
  return pen.measureText(text).width;
}

/* ---------- row chart ----------
   rows: {key, label, value, lo, hi, color, strong, hollow, suppressed}
   opts: mark "bar" or "dot", domain, ticks, tick(v), value(v), tip(row), label,
         log, zero, ref {value, label}, onPick(row) */
export function rowChart(el, initial) {
  let opts = initial, width = 0, picked = null;
  const svg = d3.select(el).append("svg").attr("role", "group");
  const [gridG, axisG, refG, rowsG] = ["grid", "tick", "ref", "rows"].map(c => svg.append("g").attr("class", c));

  function draw(animate) {
    const { rows, mark, ticks, tick, value, domain } = opts;
    const longest = d3.max(rows, d => textWidth(d.label, `${d.strong ? 700 : 400} 15px ${SERIF}`));
    const above = longest > width * 0.36;              // narrow screens: the label sits over its row
    const rowH = above ? 54 : 37, top = opts.ref ? 26 : 6, bottom = 26;
    const left = above ? 8 : Math.ceil(longest) + 14;
    const right = 16 + d3.max(rows, d => d.suppressed ? 0 : textWidth(value(d.value), "500 13px 'IBM Plex Mono', monospace"));
    const height = top + rows.length * rowH + bottom, mid = above ? 36 : rowH / 2;
    const x = (opts.log ? d3.scaleLog() : d3.scaleLinear()).domain(domain).range([left, width - right]).clamp(true);
    const base = x(opts.zero ?? domain[0]), at = d => x(d.suppressed ? domain[0] : d.value);
    const t = animate && !still ? svg.transition().duration(650).ease(d3.easeCubicInOut) : null;
    const go = s => t ? s.transition(t) : s;

    svg.attr("viewBox", `0 0 ${width} ${height}`).attr("height", height).attr("aria-label", opts.label);
    el.style.minHeight = `${height}px`;
    gridG.selectAll("line").data(ticks).join("line").attr("class", d => d === opts.zero ? "zero" : null)
      .attr("x1", x).attr("x2", x).attr("y1", top).attr("y2", height - bottom);
    axisG.selectAll("text").data(ticks).join("text").attr("text-anchor", "middle").attr("x", x).attr("y", height - 8).text(tick);
    refG.selectAll("g").data(opts.ref ? [opts.ref] : []).join(enter => {
      const g = enter.append("g");
      g.append("line");
      g.append("text").attr("y", 13);
      return g;
    }).each(function (d) {
      const g = d3.select(this), w = textWidth(d.label, `13px ${SERIF}`);
      go(g.select("line").datum(d)).attr("x1", x(d.value)).attr("x2", x(d.value)).attr("y1", top - 6).attr("y2", height - bottom);
      go(g.select("text").datum(d).text(d.label)).attr("x", Math.max(0, Math.min(width - w - 2, x(d.value) - w / 2)));
    });

    const rowAt = (d, i) => `translate(0,${top + i * rowH})`;
    const row = rowsG.selectAll("g.row").data(rows, d => d.key).join(enter => {
      const g = enter.append("g").attr("class", "row").attr("tabindex", 0).attr("transform", rowAt);
      g.append("rect").attr("class", "hit");
      g.append("text").attr("class", "name").attr("dy", ".35em");
      if (mark === "bar") g.append("path").attr("class", "shape grow");
      g.append("path").attr("class", "whisker fade").attr("d", `M${base},${mid}`);
      if (mark === "dot") g.append("circle").attr("class", "shape fade").attr("cx", base).attr("cy", mid);
      g.append("text").attr("class", "num value fade").attr("dy", ".35em").attr("x", base).attr("y", mid);
      return g;
    });
    go(row).attr("transform", rowAt);
    row.attr("role", opts.onPick ? "button" : "img").classed("selected", d => d.key === picked)
      .attr("aria-label", d => d.suppressed ? `${d.label}: too few households to report`
        : `${d.label}: ${value(d.value)}${d.lo == null ? "" : `, 95% interval ${interval(d, value)}`}`);
    // select() hands each row's datum down to its parts
    row.select(".hit").attr("width", width).attr("height", rowH);
    row.select(".name").text(d => d.label).classed("accent", d => d.strong)
      .attr("x", above ? 2 : left - 12).attr("y", above ? 13 : mid).attr("text-anchor", above ? "start" : "end");
    if (mark === "bar") {
      go(row.select(".shape").attr("fill", d => d.color)).attr("d", d => barPath(base, at(d), mid - 10, 20));
    } else {
      go(row.select(".shape").attr("fill", d => d.hollow ? PAPER : d.color).attr("stroke", d => d.hollow ? d.color : PAPER))
        .attr("stroke-width", 2).attr("cx", at).attr("cy", mid).attr("r", d => d.suppressed ? 0 : 6);
      row.select(".whisker").style("stroke", d => d.color).style("stroke-width", 2).style("opacity", null).classed("strong", true);
    }
    row.select(".whisker").attr("d", d => d.suppressed || d.lo == null ? null
      : `M${x(d.lo)},${mid - 4}v8M${x(d.lo)},${mid}H${x(d.hi)}M${x(d.hi)},${mid - 4}v8`);
    go(row.select(".value").classed("small", d => d.suppressed).text(d => d.suppressed ? "too few households" : value(d.value)))
      .attr("y", mid).attr("x", d => d.suppressed ? x(domain[0]) + 8 : Math.max(x(d.hi ?? d.value), at(d)) + 10);

    if (opts.tip) withTip(row, opts.tip);
    if (opts.onPick) {
      const pick = (e, d) => { picked = d.key; row.classed("selected", r => r.key === picked); opts.onPick(d); };
      row.on("click.pick pointerenter.pick focus.pick", pick)
        .on("keydown.pick", (e, d) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); pick(e, d); } });
    }
  }

  picked = opts.picked ?? null;
  responsive(el, w => { width = w; draw(false); });
  return { update(next) { opts = { ...opts, ...next }; if (width) draw(true); } };
}

// A bar with a rounded data end and a square baseline.
function barPath(x0, x1, y, h) {
  const w = Math.max(0, x1 - x0), r = Math.min(4, w);
  return `M${x0},${y}h${w - r}q${r},0 ${r},${r}v${h - 2 * r}q0,${r} ${-r},${r}h${r - w}z`;
}

// A block of punch-hole marks, some of them filled. With `step`, the marks from `from`
// onward fill one after another, `step` milliseconds apart, when the block is first seen.
export function holes(el, { total, filled, columns, label, gap = 4, step = 0, from = 0 }) {
  const w = 10, h = 19, lines = Math.ceil(total / columns);
  let svg = el.querySelector("svg");
  if (!svg) {
    const marks = Array.from({ length: total }, (_, i) =>
      `<rect class="slot" x="${(i % columns) * (w + gap)}" y="${Math.floor(i / columns) * (h + gap)}" width="${w}" height="${h}"/>`);
    el.insertAdjacentHTML("afterbegin",
      `<svg role="img" viewBox="-1 -1 ${columns * (w + gap) - gap + 2} ${lines * (h + gap) - gap + 2}">${marks.join("")}</svg>`);
    svg = el.querySelector("svg");
  }
  svg.setAttribute("aria-label", label);
  svg.querySelectorAll(".slot").forEach((s, i) => {
    s.classList.toggle("on", i < filled);
    if (step && i >= from && i < filled) {
      s.classList.add("punch");
      s.style.transitionDelay = `${(i - from) * step + 150}ms`;
    }
  });
  if (step) reveal(el);
}
