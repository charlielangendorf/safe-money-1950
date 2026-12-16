// An illustrative punchcard. Field positions come from the codebook. Every punch is
// invented here, and interview number 0000 was never assigned in the survey.
const d3 = window.d3;
const ROWS = ["Y", "X", "0", "1", "2", "3", "4", "5", "6", "7", "8", "9"];
const PITCH = 11, LEFT = 34, TOP = 44, GAP = 27, W = LEFT + 80 * PITCH + 18, H = TOP + 12 * GAP + 20;

// Cards 1 and 9 of an invented household: column -> punches
const MADE_UP = { 1: { 9: "0000", 13: "2", 14: "4", 15: "01", 20: "2", 21: "1", 22: "2", 26: "2", 27: "4", 30: "7", 31: "3",
  32: "3", 33: "1", 34: "1", 35: "1", 36: "1", 38: "22", 40: "2", 41: "1", 42: "5", 73: "9" },
  9: { 39: "0", 40: "1", 41: "3", 42: "0", 43: "00" } };
const START = { 1: 32, 9: 40 };   // the column each card opens on
const OCCUPATION = "Manager or official";

function punches(name) {
  let seed = name.charCodeAt(0) * 977;
  const next = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };
  const out = Array.from({ length: 80 }, () => {
    const r = next();
    return r < 0.07 ? "X" : r < 0.1 ? "Y" : r < 0.42 ? "0" : String(1 + Math.floor(next() * 9));
  });
  const put = (start, text) => [...text].forEach((ch, i) => { out[start - 1 + i] = ch; });
  put(1, "59");
  put(3, name);
  put(4, "0000");
  put(79, "20");
  Object.entries(MADE_UP[name] ?? {}).forEach(([c, text]) => put(Number(c), text));
  return out;
}

// Columns the site does not describe become plain "other answers" fields.
function withGaps(fields) {
  const out = [];
  let at = 1;
  for (const f of fields) {
    if (f.start > at) out.push({ start: at, end: f.start - 1, label: "Other answers, listed in the codebook", gap: true });
    out.push(f);
    at = f.end + 1;
  }
  return out;
}

export default function punchcard({ card_layout: layout }) {
  const el = document.getElementById("punchcard"), tabs = document.getElementById("card-tabs"), detail = document.getElementById("card-detail");
  const colX = c => LEFT + (c - 1) * PITCH;
  let card, fields, data, index, svg;

  tabs.innerHTML = layout.cards.map(c => `<button type="button" aria-label="Card ${c.card}: ${c.title}" data-card="${c.card}">${c.card}</button>`).join("");
  tabs.addEventListener("click", e => {
    const b = e.target.closest("button");
    if (b) { open(b.dataset.card); choose(home(), "instant"); }
  });

  const home = () => Math.max(0, fields.findIndex(f => START[card.card] ? f.start === START[card.card] : !f.gap && f.start > 7));

  function open(name) {
    card = layout.cards.find(c => c.card === name);
    fields = withGaps(card.fields);
    data = punches(name);
    tabs.querySelectorAll("button").forEach(b => b.setAttribute("aria-pressed", b.dataset.card === name));
    el.innerHTML = "";
    svg = d3.select(el).append("svg").attr("viewBox", `0 0 ${W} ${H}`).attr("tabindex", 0).attr("role", "group")
      .attr("aria-label", `Illustrative punchcard ${name}, ${card.title}. Use the left and right arrow keys to move between fields.`);
    const g = svg.append("g").attr("aria-hidden", "true");
    g.append("path").attr("fill", "#EFE3C4").attr("d", `M30,0H${W - 5}a5,5 0 0 1 5,5V${H - 5}a5,5 0 0 1 -5,5H5a5,5 0 0 1 -5,-5V30z`);
    const xs = d3.range(1, 81).map(c => colX(c) + PITCH / 2).join(" ");
    const print = (cls, y, text) => g.append("text").attr("class", cls).attr("x", xs).attr("y", y).attr("text-anchor", "middle").text(text);
    print("typed", 14, data.join(""));
    g.append("text").attr("class", "title").attr("x", LEFT).attr("y", 33).text(`CARD ${name}   ${card.title.toUpperCase()}   (ILLUSTRATIVE)`);
    ROWS.forEach((r, i) => {
      const y = TOP + i * GAP + GAP / 2 + 3.5;
      g.append("text").attr("class", "rowname").attr("x", 20).attr("y", y).attr("text-anchor", "middle").text(r);
      if (i > 1) print("digits", y, r.repeat(80));
    });
    g.append("text").attr("class", "cols").attr("y", H - 8).attr("text-anchor", "middle")
      .selectAll("tspan").data(d3.range(1, 81)).join("tspan").attr("x", c => colX(c) + PITCH / 2).text(c => c);
    g.append("path").attr("class", "hole").attr("d",
      data.map((ch, i) => `M${colX(i + 1) + 2.4},${TOP + ROWS.indexOf(ch) * GAP + 5}h6.2v17h-6.2z`).join(""));
    svg.append("rect").attr("class", "mark").attr("y", TOP - 4).attr("height", 12 * GAP + 8).attr("rx", 2);
    svg.append("g").selectAll("rect").data(fields).join("rect").attr("class", "field-hit")
      .attr("x", f => colX(f.start)).attr("y", 0).attr("width", f => (f.end - f.start + 1) * PITCH).attr("height", H)
      .on("pointerenter", (e, f) => { if (e.pointerType === "mouse") choose(fields.indexOf(f)); })
      .on("click", (e, f) => choose(fields.indexOf(f)));
    svg.on("keydown", e => {
      const d = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
      if (d) { e.preventDefault(); step(d); }
    });
  }

  function choose(i, scroll) {
    index = (i + fields.length) % fields.length;
    const f = fields[index], code = data.slice(f.start - 1, f.end).join("");
    svg.select(".mark").attr("x", colX(f.start)).attr("width", (f.end - f.start + 1) * PITCH);
    const meaning = f.codes?.[code] ?? (card.card === "1" && f.start === 38 ? OCCUPATION : null);
    const extra = f.start === 79 ? " Households in oversampled neighborhoods got smaller weights." : "";
    detail.innerHTML = `<p class="where">Card ${card.card}, ${f.start === f.end ? `column ${f.start}` : `columns ${f.start}–${f.end}`}</p><p class="what"></p>`
      + (f.gap ? "" : `<p class="punched">Punched on this made-up card: <code>${code}</code>${meaning ? `, “${meaning}”` : ""}.${extra}</p>`);
    detail.querySelector(".what").textContent = f.label;
    if (scroll && el.scrollWidth > el.clientWidth) {
      el.scrollTo({ left: colX(f.start) * el.scrollWidth / W - el.clientWidth / 2, behavior: scroll });
    }
  }
  const step = d => choose(index + d, "smooth");
  document.getElementById("card-prev").addEventListener("click", () => step(-1));
  document.getElementById("card-next").addEventListener("click", () => step(1));

  open("9");
  choose(home(), "instant");
  tabs.scrollLeft = tabs.scrollWidth;   // on a phone, bring tab 9 into view
}
