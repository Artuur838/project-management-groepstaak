"""Analysis of the mixed FBI extension (my_Experiment3_j30_fbi_mixed.py).

Compares mixed FBI with standard FBI (same SGS as the baseline) and with
the best fixed combination (backward parallel + forward serial), always against the
published optimum (j30opt.sm). Main results use the 360 projects with RS < 1.0, as in the
rest of the report; RS levels use all 480 projects.

Input:
  Summary_Files/Experiment_3_j30_study/fbi_mixed/j30_fbi_mixed_results.csv  (mixed FBI)
  Summary_Files/Experiment_3_j30_study/fbi_all26/j30_fbi_all26_results.csv  (consistency check)
All computation times come from the mixed run, so they are measured on one computer.
  Example_Files/j30opt.sm

Output (Summary_Files/Experiment_3_j30_study/fbi_mixed/):
  tableM1_overall.csv        - standard, fixed and mixed FBI on the 26 heuristics
  tableM2_best_of_26.csv     - best of 26 after each FBI variant (extends table 9)
  tableM3_per_heuristic.csv  - deviation per heuristic: baseline, standard FBI, mixed FBI
  tableM4_per_parameter.csv  - deviation per RS (480), RF and NC (360) level
  tableM5_combinations.csv   - how often each backward/forward combination was chosen
  summary.txt                - all numbers quoted in the report
  figM1_per_heuristic.png, figM2_per_rs.png
"""

from __future__ import annotations

import csv
import re
import statistics
import sys
from pathlib import Path

import matplotlib.pyplot as plt
from scipy.stats import wilcoxon

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from Python_Experiments.my_Experiment3_j30_analysis import (  # noqa: E402
    INK,
    INK2,
    NC_VALUES,
    RF_VALUES,
    RS_VALUES,
    SERIES,
    parameters,
    read_optima,
    style,
)
from Python_Experiments.my_Experiment3_j30_study import PRIORITY_RULES  # noqa: E402

BASE = PROJECT_ROOT / "Summary_Files" / "Experiment_3_j30_study"
OUT = BASE / "fbi_mixed"
MIXED = OUT / "j30_fbi_mixed_results.csv"
ALL26 = BASE / "fbi_all26" / "j30_fbi_all26_results.csv"
SGS = ("Serial", "Parallel")
HEURISTICS = [(r, s) for r in PRIORITY_RULES for s in SGS]
COMBINATIONS = ("serial_serial", "serial_parallel", "parallel_serial", "parallel_parallel")

mean = statistics.mean


def gap(ms, ref):
    return (ms - ref) / ref * 100


def load():
    """One record per project x heuristic with baseline, standard, fixed and mixed FBI."""
    optima = read_optima()
    data, info = {}, {}
    with ALL26.open(encoding="utf-8") as f:
        exp1 = {(r["instance"], r["priority_rule"], r["sgs"], r["fbi_sgs"]): int(r["fbi_makespan"])
                for r in csv.DictReader(f)}
    with MIXED.open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            i, rule, sgs = r["instance"], r["priority_rule"], r["sgs"]
            nc, rf, rs = parameters(int(re.match(r"j30(\d+)_\d+", i).group(1)))
            info[i] = {"nc": nc, "rf": rf, "rs": rs, "opt": optima[i]}
            # standard FBI = same SGS as the baseline; must reproduce experiment 1
            if (int(r["std_makespan"]) != exp1[(i, rule, sgs, sgs)]
                    or int(r["std_serial_makespan"]) != exp1[(i, rule, sgs, "Serial")]):
                raise ValueError(f"{i} {rule}-{sgs}: standard FBI differs from experiment 1")
            data[(i, rule, sgs)] = {
                "base": int(r["base_makespan"]), "std": int(r["std_makespan"]),
                "std_serial": int(r["std_serial_makespan"]),
                "std_parallel": exp1[(i, rule, sgs, "Parallel")],
                "fixed": int(r["fixed_ps_makespan"]), "mixed": int(r["mixed_makespan"]),
                "it": int(r["mixed_iterations"]),
                "used": {c: int(r[f"used_{c}"]) for c in COMBINATIONS},
                "t_base": float(r["time_base_ms"]), "t_std": float(r["time_std_ms"]),
                "t_std_serial": float(r["time_std_serial_ms"]),
                "t_fixed": float(r["time_fixed_ps_ms"]), "t_mixed": float(r["time_mixed_ms"]),
            }
    return data, info


def write_csv(name, rows):
    with (OUT / name).open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def main():
    data, info = load()
    insts = sorted(info)
    hard = [i for i in insts if info[i]["rs"] < 1.0]
    lines = [f"Projects: {len(insts)} ({len(hard)} with RS < 1.0); heuristic runs: {len(data)}"]

    def dev(i, ms):
        return gap(ms, info[i]["opt"])

    for x in data.values():
        if min(x["mixed"], x["fixed"]) > x["base"]:
            raise ValueError("FBI longer than its baseline")
    if any(x["mixed"] < info[i]["opt"] for (i, _, _), x in data.items()):
        raise ValueError("schedule shorter than the published optimum")
    lines.append("Check: standard FBI identical to experiment 1; no schedule shorter than the optimum; "
                 "no FBI schedule longer than its baseline")

    # ---------- Table M1: the 26 heuristics, avg. per SGS ----------
    def summarise(label, keys, col, tcols):
        vals = [(i, data[(i, r, s)]) for i in hard for r, s in keys]
        return {"method": label,
                "dev_opt": round(mean(dev(i, x[col]) for i, x in vals), 2),
                "pct_optimal": round(100 * mean(x[col] == info[i]["opt"] for i, x in vals), 1),
                "ms": round(mean(sum(x[t] for t in tcols) for _, x in vals), 2)}

    ser = [h for h in HEURISTICS if h[1] == "Serial"]
    par = [h for h in HEURISTICS if h[1] == "Parallel"]
    lftp = [("LFT", "Parallel")]
    m1 = []
    for name, keys in (("serial", ser), ("parallel", par), ("all 26", HEURISTICS), ("LFT parallel", lftp)):
        m1 += [summarise(f"Baseline ({name})", keys, "base", ["t_base"]),
               summarise(f"Standard FBI ({name})", keys, "std", ["t_base", "t_std"]),
               summarise(f"Fixed FBI parallel/serial ({name})", keys, "fixed", ["t_base", "t_fixed"]),
               summarise(f"Mixed FBI ({name})", keys, "mixed", ["t_base", "t_mixed"])]
    write_csv("tableM1_overall.csv", m1)
    lines.append("\nTable M1 (360 projects): dev. opt % | % optimal | ms/project")
    lines += [f"  {t['method']:42} {t['dev_opt']:6.2f} {t['pct_optimal']:6.1f} {t['ms']:7.2f}" for t in m1]

    runs = [(i, data[(i, r, s)]) for i in hard for r, s in HEURISTICS]
    for other, label in (("std", "standard FBI"), ("fixed", "fixed parallel/serial FBI")):
        better = sum(x["mixed"] < x[other] for _, x in runs)
        worse = sum(x["mixed"] > x[other] for _, x in runs)
        p = wilcoxon([x[other] for _, x in runs], [x["mixed"] for _, x in runs]).pvalue
        p_txt = f"{p:.3g}" if p > 0 else "< 1e-300"
        lines.append(f"  mixed vs {label}: shorter in {better}, longer in {worse} of {len(runs)} runs; "
                     f"Wilcoxon p = {p_txt}")
    sep = mean(dev(i, min(x["std_serial"], x["std_parallel"])) for i, x in runs)
    lines.append(f"  standard serial AND parallel FBI run separately, best kept: {sep:.2f}%")
    its = [x["it"] for _, x in runs]
    lines.append(f"  mixed FBI iterations: mean {mean(its):.2f}, max {max(its)}, "
                 f"<= 2 iterations in {100 * mean(v <= 2 for v in its):.1f}% of the runs")

    # ---------- Table M2: best of 26 after FBI ----------
    def best26(i, col, tcol):
        xs = [data[(i, r, s)] for r, s in HEURISTICS]
        return min(x[col] for x in xs), sum(x["t_base"] + (x[tcol] if tcol else 0) for x in xs)

    m2_spec = [("Best of 26 baselines", "base", None),
               ("Standard serial FBI on all 26, best kept", "std_serial", "t_std_serial"),
               ("Fixed FBI parallel/serial on all 26, best kept", "fixed", "t_fixed"),
               ("Mixed FBI on all 26, best kept", "mixed", "t_mixed")]
    m2 = []
    for label, col, tcol in m2_spec:
        vals = {i: best26(i, col, tcol) for i in insts}
        m2.append({"method": label,
                   "dev_opt": round(mean(dev(i, vals[i][0]) for i in hard), 2),
                   "pct_optimal": round(100 * mean(vals[i][0] == info[i]["opt"] for i in hard), 1),
                   "ms": round(mean(vals[i][1] for i in hard), 1),
                   "dev_opt_all480": round(mean(dev(i, vals[i][0]) for i in insts), 2)})
    write_csv("tableM2_best_of_26.csv", m2)
    lines.append("\nTable M2 (360 projects): dev. opt % | % optimal | ms/project | (all 480)")
    lines += [f"  {t['method']:48} {t['dev_opt']:6.2f} {t['pct_optimal']:6.1f} {t['ms']:7.1f} "
              f"({t['dev_opt_all480']:.2f}%)" for t in m2]

    # ---------- Table M3: per heuristic ----------
    m3 = []
    for rule, sgs in HEURISTICS:
        xs = [(i, data[(i, rule, sgs)]) for i in hard]
        m3.append({"rule": rule, "sgs": sgs,
                   "base_dev": mean(dev(i, x["base"]) for i, x in xs),
                   "std_fbi_dev": mean(dev(i, x["std"]) for i, x in xs),
                   "mixed_fbi_dev": mean(dev(i, x["mixed"]) for i, x in xs),
                   "mixed_optimal_pct": 100 * mean(x["mixed"] == info[i]["opt"] for i, x in xs)})
    for key, rk in (("base_dev", "base_rank"), ("std_fbi_dev", "std_rank"), ("mixed_fbi_dev", "mixed_rank")):
        for rank, h in enumerate(sorted(m3, key=lambda h: h[key]), start=1):
            h[rk] = rank
    m3.sort(key=lambda h: h["base_dev"])
    write_csv("tableM3_per_heuristic.csv",
              [{k: (round(v, 2) if isinstance(v, float) else v) for k, v in h.items()} for h in m3])
    spread = {k: max(h[k] for h in m3) - min(h[k] for h in m3) for k in ("base_dev", "std_fbi_dev", "mixed_fbi_dev")}
    lines.append("\nTable M3 (360 projects): rule sgs | base | standard FBI | mixed FBI | mixed % opt | ranks")
    lines += [f"  {h['rule']:5} {h['sgs']:8} {h['base_dev']:6.2f} {h['std_fbi_dev']:6.2f} {h['mixed_fbi_dev']:6.2f} "
              f"{h['mixed_optimal_pct']:5.1f}  {h['base_rank']:3} {h['std_rank']:3} {h['mixed_rank']:3}" for h in m3]
    lines.append(f"  spread best-worst heuristic: baseline {spread['base_dev']:.2f} pp, standard FBI "
                 f"{spread['std_fbi_dev']:.2f} pp, mixed FBI {spread['mixed_fbi_dev']:.2f} pp")
    lines.append("  mixed FBI top 5: " + ", ".join(f"{h['rule']}-{h['sgs']}"
                                                  for h in sorted(m3, key=lambda h: h["mixed_rank"])[:5]))

    # ---------- Table M4: per parameter level ----------
    m4 = []
    for name, key, values, pool in (("RS", "rs", RS_VALUES, insts), ("RF", "rf", RF_VALUES, hard),
                                    ("NC", "nc", NC_VALUES, hard)):
        for v in values:
            xs = [(i, data[(i, r, s)]) for i in pool if info[i][key] == v for r, s in HEURISTICS]
            b, st, mx = (mean(dev(i, x[c]) for i, x in xs) for c in ("base", "std", "mixed"))
            m4.append({"parameter": name, "level": v, "base_dev": round(b, 2), "std_fbi_dev": round(st, 2),
                       "mixed_fbi_dev": round(mx, 2), "extra_reduction_pp": round(st - mx, 2),
                       "share_removed_std_pct": round(100 * (b - st) / b, 1) if b > 0 else 0.0,
                       "share_removed_mixed_pct": round(100 * (b - mx) / b, 1) if b > 0 else 0.0})
    write_csv("tableM4_per_parameter.csv", m4)
    lines.append("\nTable M4 (dev. opt %): parameter level | base | standard | mixed | extra red. pp | "
                 "share removed std % | mixed %")
    lines += [f"  {t['parameter']} {t['level']:5} {t['base_dev']:6.2f} {t['std_fbi_dev']:6.2f} {t['mixed_fbi_dev']:6.2f} "
              f"{t['extra_reduction_pp']:6.2f} {t['share_removed_std_pct']:5.1f} {t['share_removed_mixed_pct']:5.1f}"
              for t in m4]

    # ---------- Table M5: which combination was chosen ----------
    total = sum(x["used"][c] for x in data.values() for c in COMBINATIONS)
    m5 = [{"backward_forward": c.replace("_", "/"),
           "accepted_improvements": sum(x["used"][c] for x in data.values()),
           "share_pct": round(100 * sum(x["used"][c] for x in data.values()) / total, 1)} for c in COMBINATIONS]
    write_csv("tableM5_combinations.csv", m5)
    lines.append("\nTable M5: improving steps per backward/forward combination")
    lines += [f"  {t['backward_forward']:18} {t['accepted_improvements']:6} ({t['share_pct']:.1f}%)" for t in m5]
    switched = sum(1 for x in data.values() if sum(v > 0 for v in x["used"].values()) > 1)
    lines.append(f"  runs in which mixed FBI used more than one combination: {switched}")

    (OUT / "summary.txt").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))

    # ---------- Figure M1: per heuristic ----------
    order = sorted(m3, key=lambda h: h["base_dev"], reverse=True)
    fig, ax = plt.subplots(figsize=(7.5, 7))
    style(ax)
    ax.yaxis.grid(False)
    ax.xaxis.grid(True, color="#e4e3df", linewidth=0.8)
    ys = list(range(len(order)))
    for y, h in zip(ys, order):
        ax.plot([h["mixed_fbi_dev"], h["base_dev"]], [y, y], color="#d6d4cf", linewidth=1.2, zorder=1)
    for key, color, label, marker in (("base_dev", "#b3b1ab", "Baseline", "o"),
                                      ("std_fbi_dev", SERIES[0], "Standard FBI", "o"),
                                      ("mixed_fbi_dev", SERIES[1], "Mixed FBI", "D")):
        ax.scatter([h[key] for h in order], ys, color=color, s=34, marker=marker, zorder=3,
                   edgecolor="#fcfcfb", linewidth=0.8, label=label)
    ax.set_yticks(ys, [f"{h['rule']}-{h['sgs'][0]}" for h in order])
    ax.set_xlabel("Avg. deviation from optimum (%), 360 projects with RS < 1.0", color=INK2, fontsize=9)
    ax.set_xlim(left=0)
    ax.legend(frameon=False, fontsize=9, loc="upper right")
    ax.set_title("Baseline, standard FBI and mixed FBI per heuristic", color=INK, fontsize=10, loc="left")
    fig.tight_layout()
    fig.savefig(OUT / "figM1_per_heuristic.png", dpi=200, facecolor="#fcfcfb")
    plt.close(fig)

    # ---------- Figure M2: per RS level ----------
    rs_rows = [t for t in m4 if t["parameter"] == "RS"]
    fig, ax = plt.subplots(figsize=(7, 4.4))
    style(ax)
    width = 0.26
    x = list(range(len(rs_rows)))
    for k, (key, color, label) in enumerate((("base_dev", "#b3b1ab", "Baseline (avg. 26)"),
                                             ("std_fbi_dev", SERIES[0], "Standard FBI"),
                                             ("mixed_fbi_dev", SERIES[1], "Mixed FBI"))):
        xs = [xi + (k - 1) * (width + 0.02) for xi in x]
        hs = [t[key] for t in rs_rows]
        ax.bar(xs, hs, width=width, color=color, label=label, edgecolor="#fcfcfb", linewidth=1.5)
        for xi, hv in zip(xs, hs):
            ax.text(xi, hv + 0.2, f"{hv:.1f}", ha="center", va="bottom", fontsize=8, color=INK2)
    ax.set_xticks(x, [str(t["level"]) for t in rs_rows])
    ax.set_xlabel("RS (resource strength, low = scarce)", color=INK2, fontsize=9)
    ax.set_ylabel("Avg. deviation from optimum (%)", color=INK2, fontsize=9)
    ax.legend(frameon=False, fontsize=9)
    fig.tight_layout()
    fig.savefig(OUT / "figM2_per_rs.png", dpi=200, facecolor="#fcfcfb")
    plt.close(fig)
    print(f"\nSaved to {OUT}")


if __name__ == "__main__":
    main()
