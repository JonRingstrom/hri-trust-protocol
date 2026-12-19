"""Benchmark tests of the power simulation and the pilot estimate against known statistical answers.
Run from the tool folder: python dev/test_stats.py (about five minutes). Each check has a tolerance that allows for
Monte Carlo error; a failure means the engine disagrees with the benchmark by more than chance would explain."""
import json, math, subprocess, sys
from pathlib import Path

import numpy as np
from scipy import stats
from scipy.special import expit

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "python"))
import core  # noqa: E402

fails = 0


def check(name, cond, detail=""):
    global fails
    print(("OK   " if cond else "FAIL ") + name, detail)
    fails += not cond


PH = [3, 12]  # the worked example: 3 wrong trials in the high phase, 12 in the lower one

# 1. Type I error: with no real difference the main test should be significant in about 5% of studies.
for sd in (1.0, 3.0):
    r = core.simulate_power_detail(0.45, 0.0, sd, 30, PH, 0.05, 600, seed=101)
    check(f"type I error near 5% (SD {sd}, 30 per condition, 600 studies)", 0.025 <= r["power"] <= 0.085 and r["failed"] == 0,
          f"{r['power']:.3f}, failed fits {r['failed']}")

# 2. With (almost) no differences between participants the model reduces to comparing two proportions, whose power
#    has a closed form (normal approximation on n * k trials per condition).
for n, d in ((30, 0.10), (20, 0.15)):
    k = 15
    p1, p2 = 0.45, 0.45 + d
    N = n * k
    pbar = (p1 + p2) / 2
    se0, se1 = math.sqrt(2 * pbar * (1 - pbar) / N), math.sqrt(p1 * (1 - p1) / N + p2 * (1 - p2) / N)
    analytic = stats.norm.cdf((d - 1.959964 * se0) / se1)
    r = core.simulate_power_detail(0.45, d, 0.01, n, [k], 0.05, 600, seed=202)
    check(f"no participant differences: matches the two-proportion formula (n {n}, {round(100 * d)} points)",
          abs(r["power"] - analytic) < 0.07, f"simulated {r['power']:.3f}, formula {analytic:.3f}")

# 3. Power rises with participants and with the size of the difference.
pw = [core.simulate_power_detail(0.45, 0.2, 1.0, n, PH, 0.05, 300, seed=303)["power"] for n in (10, 30, 60)]
check("power rises with participants (10, 30, 60 per condition)", pw[0] < pw[1] < pw[2], str(pw))
pw = [core.simulate_power_detail(0.45, d, 1.0, 20, PH, 0.05, 300, seed=304)["power"] for d in (0.1, 0.2, 0.3)]
check("power rises with the difference (10, 20, 30 points)", pw[0] < pw[1] < pw[2], str(pw))

# 4. More differences between participants lower power.
pw = [core.simulate_power_detail(0.45, 0.2, sd, 30, PH, 0.05, 300, seed=305)["power"] for sd in (0.5, 1.5, 3.0)]
check("power falls as participants differ more (SD 0.5, 1.5, 3.0)", pw[0] > pw[1] > pw[2], str(pw))

# 5. The pilot estimate recovers known values from a large simulated pilot, and its 95% range contains the truth.
rng = np.random.default_rng(7)
true_rate, true_sd, n_p = 0.45, 1.0, 150
y = rng.binomial(15, expit(math.log(true_rate / (1 - true_rate)) + rng.normal(0, true_sd, n_p)))
est = core.pilot_estimate(core.pilot_rows_from_counts("\n".join(f"15, {v}" for v in y)))
check("pilot estimate recovers the typical rate and the SD (150 simulated participants)",
      abs(est["rate"] - true_rate) < 0.06 and abs(est["sd"] - true_sd) < 0.25 and est["sd_lo"] < true_sd < est["sd_hi"]
      and est["rate_lo"] < true_rate < est["rate_hi"],
      f"rate {est['rate']:.3f} ({est['rate_lo']:.3f} to {est['rate_hi']:.3f}), SD {est['sd']:.2f} ({est['sd_lo']:.2f} to {est['sd_hi']:.2f})")
check("the cautious SD lies between the estimate and the 95% upper limit", est["sd"] <= est["sd_cautious"] <= est["sd_hi"],
      f"{est['sd']:.2f} <= {est['sd_cautious']:.2f} <= {est['sd_hi']:.2f}")

# 6. Coverage of the pilot's 95% SD range in small pilots (12 participants): should contain the true SD in most pilots.
cover, n_rep = 0, 60
for i in range(n_rep):
    yy = rng.binomial(15, expit(math.log(0.45 / 0.55) + rng.normal(0, 1.0, 12)))
    e = core.pilot_estimate(core.pilot_rows_from_counts("\n".join(f"15, {v}" for v in yy)))
    cover += e["sd_lo"] <= 1.0 <= (e["sd_hi"] if e["sd_hi"] is not None else 99)
check("95% SD range of 12-person pilots contains the true SD in most pilots (60 pilots)", cover / n_rep >= 0.85, f"{cover}/{n_rep}")

# 7. No failed fits in demanding settings (large SD, low rate, small groups).
r = core.simulate_power_detail(0.07, 0.2, 3.0, 10, PH, 0.05, 200, seed=707)
check("no failed fits with SD 3, rate 7%, 10 per condition", r["failed"] <= 2, f"failed {r['failed']} of 200")

# 8. The browser engine agrees with this one within Monte Carlo error (different random numbers, same model).
js = ("const M=require(process.argv[1]);const r=M.simulatePowerDetail(0.45,0.2,1.0,30,[3,12],0.05,400,12345);"
      "console.log(JSON.stringify(r));")
root = Path(__file__).resolve().parent.parent
out = subprocess.run(["node", "-e", js, str(root / "web" / "src" / "mathlib.js")], capture_output=True, text=True, check=True)
rj = json.loads(out.stdout)
rp = core.simulate_power_detail(0.45, 0.2, 1.0, 30, PH, 0.05, 400, seed=12345)
check("browser and desktop engines agree (30 per condition, 20 points, 400 studies each)",
      abs(rj["power"] - rp["power"]) < 0.07 and rj["failed"] == 0, f"browser {rj['power']:.3f}, desktop {rp['power']:.3f}")

print("ALL OK" if not fails else f"{fails} FAILED")
sys.exit(1 if fails else 0)
