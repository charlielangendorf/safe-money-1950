// Number formats and lookups shared by the page and the Node tests.
export const pct = (v, d = 1) => `${v.toFixed(d)}%`;
export const pts = v => `${v < 0 ? "−" : "+"}${Math.abs(v).toFixed(1)}`;
export const int = v => Math.round(v).toLocaleString("en-US");

export const usd = v => `$${int(v)}`;

export const FORMATS = {
  pct0: v => pct(v, 0),
  pct1: v => pct(v),
  prob1: v => pct(v * 100),
  abs1: v => Math.abs(v).toFixed(1),
  int,
  usd,
  year: v => String(v),
};

// "file.list[key=value].field" -> the value inside the loaded JSON files
export function lookup(data, path) {
  const steps = path.match(/[^.[\]]+(?:\[[^\]]*\])?/g);
  return steps.reduce((node, step) => {
    const [, name, key, want] = step.match(/^([^[]+)(?:\[([^=]+)=(.*)\])?$/);
    const next = node[name];
    return key ? next.find(item => String(item[key]) === want) : next;
  }, data);
}

export function numberFor(data, spec) {
  const [path, format] = spec.split("|");
  const value = lookup(data, path);
  if (typeof value !== "number") throw new Error(`No number at ${path}`);
  return FORMATS[format](value);
}
