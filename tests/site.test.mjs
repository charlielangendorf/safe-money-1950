// node --test tests/site.test.mjs
// Checks the calculator against Python, and every number in the page text against the data.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { predict, range, setJob, TYPICAL, encode, decode, incomeAt, positionOf, describe, formatChance, INCOME } from "../docs/js/model.js";
import { numberFor } from "../docs/js/format.js";
import { stamped } from "../tools/stamp.mjs";

const docs = new URL("../docs/", import.meta.url);
const read = path => readFileSync(new URL(path, docs), "utf8");
const data = Object.fromEntries(readdirSync(new URL("data/", docs)).filter(f => f.endsWith(".json"))
  .map(f => [f.slice(0, -5), JSON.parse(read(`data/${f}`))]));
const model = data.model_coefficients;

test("calculator matches the Python predictions", () => {
  assert.ok(data.model_checks.length >= 3);
  for (const c of data.model_checks) {
    assert.ok(Math.abs(predict(model, c.inputs) - c.probability) < 1e-6, c.name);
    const [lo, hi] = range(model, c.inputs);
    assert.ok(Math.abs(lo - c.lo) < 1e-4 && Math.abs(hi - c.hi) < 1e-4, `${c.name}: range`);
  }
});

test("calculator opens on the typical household from the data", () => {
  assert.deepEqual(TYPICAL, data.model_checks[0].inputs);
  assert.equal(TYPICAL.income, data.dollars.median_income);
});

test("the business answer follows the job, but keeps the reader's own choice", () => {
  const yes = { ...TYPICAL, owns_business: 1 };
  let [p, byJob] = setJob(TYPICAL, "Self-employed business", false);
  assert.equal(p.owns_business, 1);
  assert.equal(setJob(p, "Retired", byJob)[0].owns_business, 0);
  [p, byJob] = setJob(yes, "Self-employed business", false);
  assert.equal(setJob(p, "Retired", byJob)[0].owns_business, 1);
});

test("share links survive a round trip for every category", () => {
  const base = data.model_checks[1].inputs;
  for (const [field, categories] of Object.entries(model.categories)) {
    for (const category of Object.keys(categories)) {
      const p = { ...base, [field]: category, south: 1 };
      assert.deepEqual(decode(encode(p), model, base), p);
      assert.doesNotMatch(describe(p), /undefined/);
    }
  }
});

test("bad share links fall back to the default household", () => {
  const base = data.model_checks[0].inputs;
  assert.deepEqual(decode("income=-5&edu=<script>&south=9", model, base), base);
  assert.deepEqual(decode("income=99999999", model, base), base);
});

test("income slider covers its range without going backwards", () => {
  assert.equal(incomeAt(0), INCOME.min);
  assert.equal(incomeAt(1000), INCOME.max);
  for (let i = 1; i <= 1000; i++) assert.ok(incomeAt(i) >= incomeAt(i - 1));
  assert.equal(incomeAt(positionOf(6000)), 6000);
  assert.equal(formatChance(0.002), "<1%");
});

test("every number written in the page text matches the data", () => {
  const found = [...read("index.html").matchAll(/data-num="([^"]+)">([^<]*)</g)];
  assert.ok(found.length >= 20);
  for (const [, spec, text] of found) assert.equal(text, numberFor(data, spec), spec);
});

test("file versions are current (if not, run: node tools/stamp.mjs)", () => {
  const page = read("index.html");
  assert.ok(stamped(page) === page);
});

test("the page loads no scripts from other sites", () => {
  assert.doesNotMatch(read("index.html"), /<script[^>]+src="https?:/);
});

test("no placeholders are left on the page", () => {
  assert.doesNotMatch(read("index.html"), /placeholder/i);
});
