// Worked-example power table with the browser tool's code (same seeding as its Web Worker): node dev/run_example_power.js
const M = require("../web/src/mathlib.js"), fs = require("fs");
const rate = 0.45, sds = [1.0, 1.4], diffs = [0.10, 0.15, 0.20, 0.25, 0.30], ks = [10, 15, 20], ns = [10, 15, 20, 30, 40], sims = 500, seed = 20261117;
const cells = []; for (const sd of sds) for (const d of diffs) for (const k of ks) for (const n of ns) cells.push({ sd, diff: d, k, n });
const out = []; const t0 = Date.now();
// the example's phases have reliabilities 0.9 and 0.6: k = 10, 15, 20 gives 2 + 8, 3 + 12, 4 + 16 wrong trials per phase
const phaseKs = { 10: [2, 8], 15: [3, 12], 20: [4, 16] };
cells.forEach((c, i) => { const r = M.simulatePowerDetail(rate, c.diff, c.sd, c.n, phaseKs[c.k], 0.05, sims, (seed * 100003 + i) >>> 0); out.push({ ...c, phase_ks: phaseKs[c.k], power: r.power, failed: r.failed, sims }); if (i % 10 === 9) console.error(`${i + 1}/${cells.length} ${(Date.now() - t0) / 1000}s`); });
fs.writeFileSync(__dirname + "/power_example/power_results.json", JSON.stringify({ rate, sims, alpha: 0.05, seed, results: out, detectable: M.detectable(out, 0.8) }, null, 1));
console.error("done", (Date.now() - t0) / 1000, "s");
