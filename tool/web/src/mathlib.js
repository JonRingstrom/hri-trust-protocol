// ---- mathlib: random numbers, distributions, mixed logistic model, power simulation.
// Mirrors core.py. No DOM access: also runs inside the Web Worker and in Node tests.
"use strict";

function mulberry32(seed) {
  let a = seed >>> 0;
  return function () {
    a = (a + 0x6D2B79F5) >>> 0;
    let t = Math.imul(a ^ (a >>> 15), a | 1);
    t = ((t + Math.imul(t ^ (t >>> 7), t | 61)) >>> 0) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function shuffle(lst, rnd) {
  const a = lst.slice();
  for (let i = a.length - 1; i > 0; i--) {
    const j = Math.floor(rnd() * (i + 1));
    const t = a[i]; a[i] = a[j]; a[j] = t;
  }
  return a;
}

function randNormal(rnd) {
  let u = 0, v = 0;
  while (u === 0) u = rnd();
  v = rnd();
  return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v);
}

function randBinom(k, p, rnd) {
  let y = 0;
  for (let i = 0; i < k; i++) if (rnd() < p) y++;
  return y;
}

const expit = (x) => (x >= 0 ? 1 / (1 + Math.exp(-x)) : Math.exp(x) / (1 + Math.exp(x)));
const log1pexp = (x) => (x > 30 ? x : x < -30 ? Math.exp(x) : Math.log1p(Math.exp(x)));

// ---- distributions
function erfc(x) {
  const z = Math.abs(x), t = 1 / (1 + 0.5 * z);
  const r = t * Math.exp(-z * z - 1.26551223 + t * (1.00002368 + t * (0.37409196 + t * (0.09678418 +
    t * (-0.18628806 + t * (0.27886807 + t * (-1.13520398 + t * (1.48851587 + t * (-0.82215223 + t * 0.17087277)))))))));
  return x >= 0 ? r : 2 - r;
}
const chi2sf1 = (x) => (x <= 0 ? 1 : erfc(Math.sqrt(x / 2)));

function lgamma(x) {
  const c = [76.18009172947146, -86.50532032941677, 24.01409824083091, -1.231739572450155,
    0.1208650973866179e-2, -0.5395239384953e-5];
  let y = x, tmp = x + 5.5;
  tmp -= (x + 0.5) * Math.log(tmp);
  let ser = 1.000000000190015;
  for (let j = 0; j < 6; j++) ser += c[j] / ++y;
  return -tmp + Math.log(2.5066282746310005 * ser / x);
}

function betacf(a, b, x) {
  const MAXIT = 300, EPS = 3e-14, FPMIN = 1e-300;
  let qab = a + b, qap = a + 1, qam = a - 1, c = 1, d = 1 - qab * x / qap;
  if (Math.abs(d) < FPMIN) d = FPMIN;
  d = 1 / d;
  let h = d;
  for (let m = 1; m <= MAXIT; m++) {
    const m2 = 2 * m;
    let aa = m * (b - m) * x / ((qam + m2) * (a + m2));
    d = 1 + aa * d; if (Math.abs(d) < FPMIN) d = FPMIN;
    c = 1 + aa / c; if (Math.abs(c) < FPMIN) c = FPMIN;
    d = 1 / d; h *= d * c;
    aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2));
    d = 1 + aa * d; if (Math.abs(d) < FPMIN) d = FPMIN;
    c = 1 + aa / c; if (Math.abs(c) < FPMIN) c = FPMIN;
    d = 1 / d;
    const del = d * c;
    h *= del;
    if (Math.abs(del - 1) < EPS) break;
  }
  return h;
}

function ibeta(a, b, x) {
  if (x <= 0) return 0;
  if (x >= 1) return 1;
  const bt = Math.exp(lgamma(a + b) - lgamma(a) - lgamma(b) + a * Math.log(x) + b * Math.log(1 - x));
  return x < (a + 1) / (a + b + 2) ? bt * betacf(a, b, x) / a : 1 - bt * betacf(b, a, 1 - x) / b;
}

// two-sided p for t with df degrees of freedom
const tTwoSided = (t, df) => ibeta(df / 2, 0.5, df / (df + t * t));

function tQuantile(p, df) { // p in (0.5, 1)
  let lo = 0, hi = 1000;
  for (let i = 0; i < 200; i++) {
    const mid = (lo + hi) / 2;
    const cdf = 1 - tTwoSided(mid, df) / 2;
    if (cdf < p) lo = mid; else hi = mid;
  }
  return (lo + hi) / 2;
}

// ---- Gauss-Hermite nodes and weights (weight exp(-x^2)), Numerical Recipes gauher
function gauher(n) {
  const EPS = 3e-14, PIM4 = 0.7511255444649425;
  const x = new Array(n).fill(0), w = new Array(n).fill(0);
  const m = Math.floor((n + 1) / 2);
  let z = 0, pp = 0;
  for (let i = 0; i < m; i++) {
    if (i === 0) z = Math.sqrt(2 * n + 1) - 1.85575 * Math.pow(2 * n + 1, -0.16667);
    else if (i === 1) z -= 1.14 * Math.pow(n, 0.426) / z;
    else if (i === 2) z = 1.86 * z - 0.86 * x[0];
    else if (i === 3) z = 1.91 * z - 0.91 * x[1];
    else z = 2 * z - x[i - 2];
    for (let its = 0; its < 100; its++) {
      let p1 = PIM4, p2 = 0;
      for (let j = 1; j <= n; j++) {
        const p3 = p2; p2 = p1;
        p1 = z * Math.sqrt(2 / j) * p2 - Math.sqrt((j - 1) / j) * p3;
      }
      pp = Math.sqrt(2 * n) * p2;
      const z1 = z; z = z1 - p1 / pp;
      if (Math.abs(z - z1) <= EPS) break;
    }
    x[i] = z; x[n - 1 - i] = -z;
    w[i] = 2 / (pp * pp); w[n - 1 - i] = w[i];
  }
  return { x, w };
}
const GH_CACHE = {};
function hermgauss(n) { return GH_CACHE[n] || (GH_CACHE[n] = gauher(n)); }

// ---- random-intercept logistic regression, adaptive Gauss-Hermite quadrature
function glmmProblem(y, m, X, g, nNodes) {
  const n = y.length, k = X[0].length;
  const idx = Array.from({ length: n }, (_, i) => i).sort((a, b) => (g[a] - g[b]) || (a - b));
  const Y = idx.map((i) => y[i]), M = idx.map((i) => m[i]), XX = idx.map((i) => X[i]);
  const G = idx.map((i) => g[i]);
  const gidx = new Int32Array(n);
  const starts = [];
  let cur = -1;
  for (let i = 0; i < n; i++) {
    if (i === 0 || G[i] !== G[i - 1]) { starts.push(i); cur++; }
    gidx[i] = cur;
  }
  const ng = starts.length;
  const ysum = new Float64Array(ng);
  for (let i = 0; i < n; i++) ysum[gidx[i]] += Y[i];
  const gh = hermgauss(nNodes);
  const logw = gh.w.map((w, j) => Math.log(w) + gh.x[j] * gh.x[j]);
  const u = new Float64Array(ng);
  const eta = new Float64Array(n);
  function negloglik(theta) {
    for (let i = 0; i < n; i++) { let s = 0; for (let j = 0; j < k; j++) s += XX[i][j] * theta[j]; eta[i] = s; }
    const sd = Math.exp(theta[k]), sd2 = sd * sd;
    const uu = Float64Array.from(u);
    const grad = new Float64Array(ng), hess = new Float64Array(ng);
    for (let it = 0; it < 50; it++) {
      grad.fill(0); hess.fill(0);
      for (let i = 0; i < n; i++) {
        const p = expit(eta[i] + uu[gidx[i]]);
        grad[gidx[i]] -= M[i] * p; hess[gidx[i]] -= M[i] * p * (1 - p);
      }
      let mx = 0;
      for (let q = 0; q < ng; q++) {
        const gr = ysum[q] + grad[q] - uu[q] / sd2, he = hess[q] - 1 / sd2;
        let step = gr / he;
        step = Math.max(-3, Math.min(3, step));
        uu[q] -= step;
        mx = Math.max(mx, Math.abs(step));
      }
      if (mx < 1e-9) break;
    }
    u.set(uu);
    const info = new Float64Array(ng);
    for (let i = 0; i < n; i++) { const p = expit(eta[i] + uu[gidx[i]]); info[gidx[i]] += M[i] * p * (1 - p); }
    let total = 0;
    const nn = gh.x.length;
    const h = new Float64Array(nn);
    for (let q = 0; q < ng; q++) {
      const scale = 1 / Math.sqrt(info[q] + 1 / sd2);
      const end = q + 1 < ng ? starts[q + 1] : n;
      let mxh = -Infinity;
      for (let j = 0; j < nn; j++) {
        const un = uu[q] + Math.SQRT2 * scale * gh.x[j];
        let s = -un * un / (2 * sd2);
        for (let i = starts[q]; i < end; i++) { const lin = eta[i] + un; s += Y[i] * lin - M[i] * log1pexp(lin); }
        h[j] = s + logw[j];
        if (h[j] > mxh) mxh = h[j];
      }
      let se = 0;
      for (let j = 0; j < nn; j++) se += Math.exp(h[j] - mxh);
      total += Math.log(Math.SQRT2 * scale) - Math.log(sd) - 0.5 * Math.log(2 * Math.PI) + mxh + Math.log(se);
    }
    return -total;
  }
  return { negloglik, n, k, Y, M, XX };
}

function solve(A, b) { // Gaussian elimination with partial pivoting
  const n = b.length, M = A.map((r, i) => r.concat([b[i]]));
  for (let c = 0; c < n; c++) {
    let p = c;
    for (let r = c + 1; r < n; r++) if (Math.abs(M[r][c]) > Math.abs(M[p][c])) p = r;
    if (Math.abs(M[p][c]) < 1e-300) return null;
    [M[c], M[p]] = [M[p], M[c]];
    for (let r = 0; r < n; r++) {
      if (r === c) continue;
      const f = M[r][c] / M[c][c];
      for (let q = c; q <= n; q++) M[r][q] -= f * M[c][q];
    }
  }
  return M.map((r, i) => r[n] / r[i]);
}

function invert(A) {
  const n = A.length, cols = [];
  for (let j = 0; j < n; j++) {
    const e = new Array(n).fill(0); e[j] = 1;
    const c = solve(A, e);
    if (!c) return null;
    cols.push(c);
  }
  return A.map((_, i) => cols.map((c) => c[i]));
}

function minimizeBox(f, x0, lo, hi) { // projected BFGS with numerical gradient
  const n = x0.length;
  const clamp = (x) => x.map((v, i) => Math.min(hi[i], Math.max(lo[i], v)));
  let x = clamp(x0), fx = f(x);
  const grad = (x) => {
    const g = new Array(n);
    for (let i = 0; i < n; i++) {
      const h = 1e-5 * Math.max(1, Math.abs(x[i]));
      const xp = x.slice(), xm = x.slice();
      xp[i] = Math.min(hi[i], x[i] + h); xm[i] = Math.max(lo[i], x[i] - h);
      g[i] = (f(xp) - f(xm)) / (xp[i] - xm[i]);
    }
    return g;
  };
  let g = grad(x);
  let H = Array.from({ length: n }, (_, i) => Array.from({ length: n }, (_, j) => (i === j ? 1 : 0)));
  let converged = false;
  for (let it = 0; it < 200; it++) {
    // free variables: not at a bound pushing outward
    const free = x.map((v, i) => !((v <= lo[i] + 1e-12 && g[i] > 0) || (v >= hi[i] - 1e-12 && g[i] < 0)));
    let d = H.map((row, i) => (free[i] ? -row.reduce((s, h, j) => s + (free[j] ? h * g[j] : 0), 0) : 0));
    let slope = d.reduce((s, v, i) => s + v * g[i], 0);
    if (slope >= 0) { d = g.map((v, i) => (free[i] ? -v : 0)); slope = d.reduce((s, v, i) => s + v * g[i], 0); H = H.map((r, i) => r.map((_, j) => (i === j ? 1 : 0))); }
    const pg = Math.sqrt(g.reduce((s, v, i) => s + (free[i] ? v * v : 0), 0));
    if (pg < 1e-6) { converged = true; break; }
    let t = 1, xn, fn;
    for (let ls = 0; ls < 40; ls++) {
      xn = clamp(x.map((v, i) => v + t * d[i]));
      fn = f(xn);
      if (fn <= fx + 1e-4 * t * slope) break;
      t *= 0.5;
    }
    if (!(fn <= fx)) { converged = true; break; }
    const gn = grad(xn);
    const s = xn.map((v, i) => v - x[i]), yv = gn.map((v, i) => v - g[i]);
    const sy = s.reduce((a, v, i) => a + v * yv[i], 0);
    const df = fx - fn;
    x = xn; g = gn; fx = fn;
    if (sy > 1e-12) {
      const Hy = H.map((row) => row.reduce((a, h, j) => a + h * yv[j], 0));
      const yHy = yv.reduce((a, v, i) => a + v * Hy[i], 0);
      H = H.map((row, i) => row.map((h, j) => h + ((sy + yHy) * s[i] * s[j]) / (sy * sy) - (Hy[i] * s[j] + s[i] * Hy[j]) / sy));
    }
    if (df < 1e-12 * Math.max(1, Math.abs(fx)) && pg < 1e-4) { converged = true; break; }
  }
  return { x, fun: fx, converged };
}

function numHessian(f, x, eps = 1e-4) {
  const n = x.length, H = Array.from({ length: n }, () => new Array(n).fill(0));
  for (let i = 0; i < n; i++) for (let j = i; j < n; j++) {
    const v = (a, b) => { const z = x.slice(); z[i] += a; z[j] += b; return f(z); };
    H[i][j] = H[j][i] = (v(eps, eps) - v(eps, -eps) - v(-eps, eps) + v(-eps, -eps)) / (4 * eps * eps);
  }
  return H;
}

function fitGlmm(y, m, X, g, nNodes = 15, covariance = true) {
  const k = X[0].length;
  const prob = glmmProblem(y, m, X, g, nNodes);
  const ysum = y.reduce((a, b) => a + b, 0), msum = m.reduce((a, b) => a + b, 0);
  const p0 = Math.min(1 - 1e-3, Math.max(1e-3, (ysum + 0.5) / (msum + 1)));
  // least-squares start for the pooled log-odds
  const XtX = Array.from({ length: k }, (_, i) => Array.from({ length: k }, (_, j) => X.reduce((s, r) => s + r[i] * r[j], 0)));
  const Xtb = Array.from({ length: k }, (_, i) => X.reduce((s, r) => s + r[i] * Math.log(p0 / (1 - p0)), 0));
  let start = solve(XtX, Xtb) || new Array(k).fill(0);
  start = start.concat([Math.log(0.5)]);
  const lo = new Array(k).fill(-25).concat([-5]), hi = new Array(k).fill(25).concat([3]);
  const res = minimizeBox(prob.negloglik, start, lo, hi);
  const out = { beta: res.x.slice(0, k), sd: Math.exp(res.x[k]), loglik: -res.fun, converged: res.converged, se: null };
  if (covariance) {
    const cov = invert(numHessian(prob.negloglik, res.x));
    if (cov) {
      const se = cov.slice(0, k).map((r, i) => Math.sqrt(r[i]));
      if (se.every(Number.isFinite)) out.se = se;
    }
  }
  return out;
}

function lrt(y, m, X, g, drop, nNodes = 15, covariance = true) {
  const full = fitGlmm(y, m, X, g, nNodes, covariance);
  const Xr = X.map((r) => r.filter((_, j) => j !== drop));
  const red = fitGlmm(y, m, Xr, g, nNodes, false);
  const chi2 = Math.max(0, 2 * (full.loglik - red.loglik));
  return { chi2, p: chi2sf1(chi2), full };
}

// ---- power
// the comparison rate: toward 50%, the harder direction to detect (see core.py comparison_rate)
function comparisonRate(rate, diff) { return rate < 0.5 ? rate + diff : rate - diff; }
// the main test's design for simulated data (see core.py simulated_design)
function simulatedDesign(n, phaseKs) {
  const phases = phaseKs.map((kk, j) => [kk, j]).filter(([kk]) => kk > 0).map(([, j]) => j), P = phases.length;
  const rows = [];
  for (let i = 0; i < 2 * n; i++) {
    const c = i >= n ? 1 : 0, rot = (i % n) % P;
    for (let q = 0; q < P; q++) { const ph = phases[(q + rot) % P]; rows.push([i, c, phases.indexOf(ph), q, phaseKs[ph]]); }
  }
  const meanQ = rows.reduce((a, r) => a + r[3], 0) / rows.length;
  const X = rows.map(([, c, ph, q]) => { const x = [1, c]; for (let j = 1; j < P; j++) x.push(ph === j ? 1 : 0); if (P > 1) x.push(q - meanQ); return x; });
  return { X, m: rows.map((r) => r[4]), groups: rows.map((r) => r[0]), cond: rows.map((r) => r[1]) };
}
// power of the main test by simulation; see core.py simulate_power_detail
function simulatePowerDetail(rate, diff, sd, n, phaseKs, alpha, sims, seed, cancelled) {
  const other = comparisonRate(rate, diff);
  if (!(other > 0 && other < 1 && rate > 0 && rate < 1)) return null;
  const rnd = mulberry32(seed);
  const b0 = Math.log(rate / (1 - rate)), b1 = Math.log(other / (1 - other)) - b0;
  const { X, m, groups, cond } = simulatedDesign(n, phaseKs), Xr = X.map((r) => r.filter((_, j) => j !== 1));
  let hits = 0, failed = 0;
  for (let s = 0; s < sims; s++) {
    if (cancelled && cancelled()) return null;
    const u = Array.from({ length: 2 * n }, () => sd * randNormal(rnd));
    const y = m.map((mm, r) => randBinom(mm, expit(b0 + b1 * cond[r] + u[groups[r]]), rnd));
    const full = fitGlmm(y, m, X, groups, 11, false), red = fitGlmm(y, m, Xr, groups, 11, false);
    const chi2 = 2 * (full.loglik - red.loglik);
    if (!(full.converged && red.converged && Number.isFinite(chi2) && chi2 > -1e-4)) { failed++; continue; }
    if (chi2sf1(Math.max(0, chi2)) < alpha) hits++;
  }
  return { power: hits / sims, failed, sims };
}
function simulatePower(rate, diff, sd, k, n, alpha, sims, seed, cancelled, phaseKs = null) {
  const d = simulatePowerDetail(rate, diff, sd, n, phaseKs || [Math.round(k)], alpha, sims, seed, cancelled);
  return d === null ? null : d.power;
}
// 95% Wilson interval for a simulated power (Monte Carlo uncertainty)
function powerInterval(power, sims) {
  if (power === null || power === undefined || !sims) return [null, null];
  const z = 1.959964, c = (power + z * z / (2 * sims)) / (1 + z * z / sims);
  const h = z * Math.sqrt(power * (1 - power) / sims + z * z / (4 * sims * sims)) / (1 + z * z / sims);
  return [Math.max(0, c - h), Math.min(1, c + h)];
}
const MAX_FAILED_SHARE = 0.05;
function failedShare(results) {
  const sh = results.filter((r) => r.failed !== null && r.failed !== undefined && r.sims).map((r) => r.failed / r.sims);
  return sh.length ? Math.max(...sh) : 0;
}
function goldenMin(f, lo, hi, iters = 80) {
  const gr = (Math.sqrt(5) - 1) / 2;
  let a = lo, b = hi, c = b - gr * (b - a), d = a + gr * (b - a), fc = f(c), fd = f(d);
  for (let i = 0; i < iters; i++) {
    if (fc < fd) { b = d; d = c; fd = fc; c = b - gr * (b - a); fc = f(c); }
    else { a = c; c = d; fc = fd; d = a + gr * (b - a); fd = f(d); }
  }
  return Math.min(fc, fd);
}
const PILOT_SD_CAP = 20.0;
// profile-likelihood limits for the pilot's between-participant SD; see core.py profile_sd_limits
function profileSdLimits(y, m, crits) {
  const n = y.length, prob = glmmProblem(y, m, y.map(() => [1]), y.map((_, i) => i), 15), cache = new Map();
  const prof = (sd) => { if (!cache.has(sd)) cache.set(sd, -goldenMin((b0) => prob.negloglik([b0, Math.log(sd)]), -15, 15, 50)); return cache.get(sd); };
  const grid = Array.from({ length: 40 }, (_, i) => Math.exp(Math.log(0.02) + (i * (Math.log(PILOT_SD_CAP) - Math.log(0.02))) / 39));
  const vals = grid.map(prof);
  let iMax = 0; vals.forEach((v, i) => { if (v > vals[iMax]) iMax = i; });
  const loS = grid[Math.max(0, iMax - 1)], hiS = grid[Math.min(grid.length - 1, iMax + 1)];
  const lmax = Math.max(vals[iMax], -goldenMin((ls) => -prof(Math.exp(ls)), Math.log(loS), Math.log(hiS), 30));
  const dev = (sd) => 2 * (lmax - prof(sd));
  const cross = (a, b, crit) => { let la = Math.log(a), lb = Math.log(b); for (let i = 0; i < 25; i++) { const mid = (la + lb) / 2; if (dev(Math.exp(mid)) <= crit) la = mid; else lb = mid; } return Math.exp((la + lb) / 2); };
  return crits.map((crit) => {
    let upper = null, lower = 0;
    for (let j = iMax + 1; j < grid.length; j++) if (dev(grid[j]) > crit) { upper = cross(grid[j - 1], grid[j], crit); break; }
    for (let j = iMax - 1; j >= 0; j--) if (dev(grid[j]) > crit) { lower = cross(grid[j + 1], grid[j], crit); break; }
    return [lower, upper];
  });
}

// the simulations step 3 needs, without trying every combination; see core.py simple_search
function simpleSearch(sds, ns, diffs, mode, target, sim, progress, cancelled) {
  const out = []; let i = 0;
  const total = mode === "afford" ? sds.length * ns.length * diffs.length : sds.length * (1 + Math.ceil(Math.log2(Math.max(2, ns.length))));
  const run = (sd, n, d) => {
    const r = sim(sd, n, d, i); i++;
    if (r === null) return null;
    out.push({ sd, diff: d, n, power: r.power, failed: r.failed, sims: r.sims });
    if (progress) progress(i, Math.max(i, total));
    return r.power;
  };
  for (const sd of sds) {
    if (mode === "afford") {
      for (const n of ns) for (const d of diffs) {
        if (cancelled && cancelled()) return null;
        const pw = run(sd, n, d);
        if (pw !== null && pw >= target) break;
      }
    } else {
      const d = diffs[0];
      if (cancelled && cancelled()) return null;
      const pw = run(sd, ns[ns.length - 1], d);
      if (pw === null || pw < target) continue;
      let lo = 0, hi = ns.length - 1;
      while (lo < hi) {
        if (cancelled && cancelled()) return null;
        const mid = Math.floor((lo + hi) / 2), p2 = run(sd, ns[mid], d);
        if (p2 !== null && p2 >= target) hi = mid; else lo = mid + 1;
      }
    }
  }
  return out;
}

function detectable(results, target) {
  const best = new Map();
  for (const r of results) {
    const key = `${r.sd}|${r.k}|${r.n}`;
    if (!best.has(key)) best.set(key, { key: { sd: r.sd, k: r.k, n: r.n }, r: null });
    const b = best.get(key);
    if (r.power !== null && r.power >= target && (b.r === null || r.diff < b.r.diff)) b.r = r;
  }
  return [...best.values()].map(({ key, r }) => {
    const d = { ...key, smallest_diff: r === null ? null : r.diff };
    if (r !== null) { const [lo, hi] = powerInterval(r.power, r.sims); Object.assign(d, { power: r.power, power_lo: lo, power_hi: hi }); }
    return d;
  }).sort((a, b) => a.sd - b.sd || a.k - b.k || a.n - b.n);
}

if (typeof module !== "undefined") {
  module.exports = { simpleSearch, simulatePowerDetail, simulatedDesign, powerInterval, failedShare, profileSdLimits, goldenMin, comparisonRate, mulberry32, shuffle, fitGlmm, lrt, simulatePower, detectable, tTwoSided, tQuantile, chi2sf1, hermgauss, expit };
}
