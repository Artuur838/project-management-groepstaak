"""Statistical tests for the hypotheses (section Hypothesis Testing of the report).

Uses only ANOVA and the paired t-test:
  - H1-H3: three-way ANOVA (RS x RF x NC, with interactions) on the deviation from the optimum.
    J30 is a full factorial design (3 NC x 4 RF x 4 RS, 10 projects per cell), so this is the
    natural test. Done for the best single rule (LFT-Parallel) and for the average of the 26
    heuristics per project.
  - FBI improvement and H7: paired t-test per project (average over the 26 heuristics, and
    LFT-Parallel alone).
  - H5: three-way ANOVA on the FBI gain (percentage points) per project.
The unit of analysis is the project (360 projects with RS < 1.0): the 26 runs of one project
are not independent, so they are averaged per project first.

Input:
  Summary_Files/Experiment_3_j30_study/j30_all_results.csv              (baselines)
  Summary_Files/Experiment_3_j30_study/fbi_all26/j30_fbi_all26_results.csv  (standard FBI)
  Summary_Files/Experiment_3_j30_study/fbi_mixed/j30_fbi_mixed_results.csv  (mixed and fixed FBI)
  Example_Files/j30opt.sm
Output: Summary_Files/Experiment_3_j30_study/hypothesis_tests/
  anova_deviation.csv, anova_fbi_gain.csv, paired_tests.csv, summary.txt
"""

from __future__ import annotations

import csv
import itertools
import re
import statistics
import sys
from pathlib import Path

from scipy import stats

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from Python_Experiments.my_Experiment3_j30_analysis import parameters, read_optima  # noqa: E402

BASE = PROJECT_ROOT / "Summary_Files" / "Experiment_3_j30_study"
OUT = BASE / "hypothesis_tests"
FACTORS = ("RS", "RF", "NC")
mean = statistics.mean


def gap(ms, ref):
    return (ms - ref) / ref * 100


def three_way_anova(rows, y):
    """Balanced full-factorial ANOVA with all interactions.
    rows: list of dicts with keys RS, RF, NC and y. Returns a list of result dicts."""
    grand = mean(r[y] for r in rows)
    sst = sum((r[y] - grand) ** 2 for r in rows)
    ss_cells = {}
    for k in (1, 2, 3):
        for combo in itertools.combinations(FACTORS, k):
            groups = {}
            for r in rows:
                groups.setdefault(tuple(r[f] for f in combo), []).append(r[y])
            ss_cells[combo] = sum(len(v) * (mean(v) - grand) ** 2 for v in groups.values())
    effects = {}
    for combo in ss_cells:  # combinations are generated from small to large
        ss = ss_cells[combo]
        for k in range(1, len(combo)):
            for sub in itertools.combinations(combo, k):
                ss -= effects[sub]
        effects[combo] = ss
    levels = {f: len({r[f] for r in rows}) for f in FACTORS}
    dfs = {c: 1 for c in effects}
    for c in effects:
        for f in c:
            dfs[c] *= levels[f] - 1
    sse = sst - sum(effects.values())
    df_e = len(rows) - 1 - sum(dfs.values())
    mse = sse / df_e
    out = []
    for c, ss in effects.items():
        f_val = ss / dfs[c] / mse
        out.append({"effect": " x ".join(c), "df": dfs[c], "df_error": df_e, "F": f_val,
                    "p": stats.f.sf(f_val, dfs[c], df_e), "eta2": ss / sst})
    return out


def fmt_p(p):
    return "< 0.001" if p < 0.001 else f"{p:.3f}"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    optima = read_optima()

    def info(i):
        nc, rf, rs = parameters(int(re.match(r"j30(\d+)_\d+", i).group(1)))
        return {"NC": nc, "RF": rf, "RS": rs}

    # deviation per project and heuristic: baseline, standard FBI, mixed FBI, fixed FBI
    dev = {}
    with (BASE / "fbi_all26" / "j30_fbi_all26_results.csv").open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["sgs"] == r["fbi_sgs"]:  # standard FBI = same SGS as the baseline
                i = r["instance"]
                dev[(i, r["priority_rule"], r["sgs"])] = {
                    "base": gap(int(r["base_makespan"]), optima[i]),
                    "std": gap(int(r["fbi_makespan"]), optima[i])}
    with (BASE / "fbi_mixed" / "j30_fbi_mixed_results.csv").open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            i = r["instance"]
            d = dev[(i, r["priority_rule"], r["sgs"])]
            d["mixed"] = gap(int(r["mixed_makespan"]), optima[i])
            d["fixed"] = gap(int(r["fixed_ps_makespan"]), optima[i])

    projects = sorted({k[0] for k in dev})
    hard = [i for i in projects if info(i)["RS"] < 1.0]
    per_project = []
    for i in hard:
        runs = [v for k, v in dev.items() if k[0] == i]
        lft = dev[(i, "LFT", "Parallel")]
        row = {"instance": i, **info(i)}
        for m in ("base", "std", "mixed", "fixed"):
            row[f"avg_{m}"] = mean(x[m] for x in runs)
            row[f"lft_{m}"] = lft[m]
        row["gain_std"] = row["avg_base"] - row["avg_std"]
        per_project.append(row)
    lines = [f"Unit of analysis: {len(hard)} projects with RS < 1.0 (26 heuristics averaged per project)"]

    # ---------- H1-H3: three-way ANOVA on the deviation ----------
    anova_rows = []
    for label, y in (("LFT-Parallel", "lft_base"), ("Average of 26 heuristics", "avg_base")):
        res = three_way_anova(per_project, y)
        lines.append(f"\nThree-way ANOVA on deviation from optimum, {label}:")
        for r in res:
            lines.append(f"  {r['effect']:12} F({r['df']},{r['df_error']}) = {r['F']:7.2f}  p = {fmt_p(r['p']):7}  "
                         f"eta2 = {r['eta2']:.3f}")
            anova_rows.append({"series": label, **{k: (round(v, 4) if isinstance(v, float) else v)
                                                  for k, v in r.items()}})
    with (OUT / "anova_deviation.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(anova_rows[0].keys()))
        w.writeheader()
        w.writerows(anova_rows)

    # ---------- FBI improvement and H7: paired t-tests ----------
    tests = []

    def paired(label, a, b):
        x = [r[a] for r in per_project]
        y = [r[b] for r in per_project]
        t = stats.ttest_rel(x, y)
        diff = [u - v for u, v in zip(x, y)]
        d = mean(diff) / statistics.stdev(diff)
        tests.append({"comparison": label, "mean_before": round(mean(x), 2), "mean_after": round(mean(y), 2),
                      "mean_difference_pp": round(mean(diff), 2), "t": round(t.statistic, 2),
                      "df": len(x) - 1, "p": t.pvalue, "cohen_dz": round(d, 2)})
        lines.append(f"  {label:48} {mean(x):6.2f} -> {mean(y):6.2f}  t({len(x) - 1}) = {t.statistic:6.2f}  "
                     f"p = {fmt_p(t.pvalue)}  d_z = {d:.2f}")

    lines.append("\nPaired t-tests (per project, deviation from optimum %):")
    paired("Baseline vs standard FBI (avg. 26)", "avg_base", "avg_std")
    paired("Baseline vs standard FBI (LFT-Parallel)", "lft_base", "lft_std")
    paired("Standard FBI vs mixed FBI (avg. 26)", "avg_std", "avg_mixed")
    paired("Fixed parallel/serial FBI vs mixed FBI (avg. 26)", "avg_fixed", "avg_mixed")
    paired("Standard FBI vs mixed FBI (LFT-Parallel)", "lft_std", "lft_mixed")
    with (OUT / "paired_tests.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(tests[0].keys()))
        w.writeheader()
        w.writerows(tests)

    # ---------- H5: three-way ANOVA on the FBI gain ----------
    res = three_way_anova(per_project, "gain_std")
    lines.append("\nThree-way ANOVA on the gain of standard FBI (pp, avg. 26 heuristics):")
    for r in res:
        lines.append(f"  {r['effect']:12} F({r['df']},{r['df_error']}) = {r['F']:7.2f}  p = {fmt_p(r['p']):7}  "
                     f"eta2 = {r['eta2']:.3f}")
    for rs in (0.2, 0.5, 0.7):
        g = [r["gain_std"] for r in per_project if r["RS"] == rs]
        lines.append(f"  mean gain at RS {rs}: {mean(g):.2f} pp")
    with (OUT / "anova_fbi_gain.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(res[0].keys()))
        w.writeheader()
        w.writerows([{k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items()} for r in res])

    (OUT / "summary.txt").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))
    print(f"\nSaved to {OUT}")


if __name__ == "__main__":
    main()
