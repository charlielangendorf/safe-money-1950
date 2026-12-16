// The main logit and the calculator's URL codes. No DOM here, so Node can test it.
export const FIELDS = ["education", "age_group", "occupation_group", "place_size"];
export const INCOME = { min: 500, max: 15000 };

export function predict(model, p) {
  let z = model.intercept + model.log_income * Math.log(p.income)
    + model.south * Number(p.south) + model.owns_business * Number(p.owns_business);
  for (const f of FIELDS) {
    const b = model.categories[f][p[f]];
    if (b === undefined) throw new Error(`Unknown ${f}: ${p[f]}`);
    z += b;
  }
  return 1 / (1 + Math.exp(-z));
}

export const formatChance = p => p < 0.01 ? "<1%" : `${Math.round(p * 100)}%`;

// The slider is logarithmic: position 0-1000 maps to $500-$15,000.
export function incomeAt(pos) {
  const v = INCOME.min * (INCOME.max / INCOME.min) ** (pos / 1000);
  const step = v < 2000 ? 50 : v < 10000 ? 100 : 500;
  return Math.min(INCOME.max, Math.max(INCOME.min, Math.round(v / step) * step));
}
export const positionOf = income =>
  Math.round(1000 * Math.log(income / INCOME.min) / Math.log(INCOME.max / INCOME.min));

const KEYS = { education: "edu", age_group: "age", occupation_group: "job", place_size: "place" };
const slug = s => s.toLowerCase().replace(/\+/g, "plus").replace(/[^a-z0-9]+/g, "-");

export function encode(p) {
  const q = new URLSearchParams({ income: p.income });
  for (const f of FIELDS) q.set(KEYS[f], slug(p[f]));
  q.set("south", Number(p.south));
  q.set("business", Number(p.owns_business));
  return q.toString();
}

// Anything missing or invalid falls back to the default household.
export function decode(query, model, fallback) {
  const q = new URLSearchParams(query), p = { ...fallback };
  const income = Number(q.get("income"));
  if (income >= INCOME.min && income <= INCOME.max) p.income = Math.round(income);
  for (const f of FIELDS) {
    const hit = Object.keys(model.categories[f]).find(c => slug(c) === q.get(KEYS[f]));
    if (hit) p[f] = hit;
  }
  if (/^[01]$/.test(q.get("south") ?? "")) p.south = Number(q.get("south"));
  if (/^[01]$/.test(q.get("business") ?? "")) p.owns_business = Number(q.get("business"));
  return p;
}

const WORDS = {
  education: {
    "None": "head of household with no schooling", "Grammar school": "head of household with a grammar school education",
    "High school": "head of household with a high school education", "College": "college-educated head of household",
  },
  occupation_group: {
    "Professional": "working as a professional", "Manager/official": "working as a manager or official",
    "Self-employed business": "self-employed in business", "Clerical/sales": "in clerical or sales work",
    "Skilled/semi-skilled": "in skilled or semi-skilled work", "Unskilled/service": "in unskilled or service work",
    "Farm operator": "running a farm", "Retired": "retired", "Unemployed": "unemployed",
    "Housewife/student": "a housewife or student",
  },
  place_size: {
    "Metro central city": "a big city", "Metro suburb/rural": "a big city’s suburbs",
    "City 50,000+": "a city of 50,000 or more", "City 2,500-50,000": "a city of 2,500 to 50,000",
    "Town under 2,500": "a town of under 2,500", "Open country": "the open country",
  },
};
export const PLACE_LABELS = {
  "Metro central city": "Big city (metro area)", "Metro suburb/rural": "Suburb or outskirts of a big city",
  "City 50,000+": "Other city, 50,000 or more", "City 2,500-50,000": "City of 2,500 to 50,000",
  "Town under 2,500": "Town under 2,500", "Open country": "Open country",
};

export function describe(p) {
  const age = p.age_group === "65+" ? "aged 65 or older" : `aged ${p.age_group.replace("-", "–")}`;
  const region = Number(p.south) ? "in the South" : "outside the South";
  const business = Number(p.owns_business) ? " and owning a business" : "";
  return `A ${WORDS.education[p.education]}, ${age}, ${WORDS.occupation_group[p.occupation_group]}${business}, `
    + `with $${p.income.toLocaleString("en-US")} a year, in ${WORDS.place_size[p.place_size]} ${region}`;
}
