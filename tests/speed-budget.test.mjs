// Speed budget gate (JHW #391): the reader (site/) and a public build, measured in headless Chrome on the
// throttled slow-phone profile and compared with tools/speed-budget.json. Run by tools/ci_local.py as its
// own suite, "speed-budget"; skipped when Chrome is not installed.
import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { chromeBin } from "../tools/perf_reader.mjs";
import { loadBudget, measureBudget, compare, table } from "../tools/speed_budget.mjs";

const CHROME = chromeBin();
const SKIP = fs.existsSync(CHROME) ? false : `Chrome is not installed here (looked for ${CHROME}; set CHROME_BIN)`;

test("the reader and the public site stay within the speed budget", { skip: SKIP, timeout: 20 * 60 * 1000 }, async () => {
  const budget = await loadBudget();
  const measured = await measureBudget(budget, { log: m => process.stderr.write(m + "\n") });
  const rows = compare(budget, measured);
  const report = table(rows);
  process.stderr.write(report);
  const over = rows.filter(r => !r.ok);
  assert.equal(over.length, 0, `over budget:\n${table(over)}\nfull report:\n${report}`);
});
