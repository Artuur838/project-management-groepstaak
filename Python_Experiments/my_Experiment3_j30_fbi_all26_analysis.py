"""Analysis of FBI experiment 1 (my_Experiment3_j30_fbi_all26.py).

Input:
  Summary_Files/Experiment_3_j30_study/fbi_all26/j30_fbi_all26_results.csv
  Summary_Files/Experiment_3_j30_study/fbi/j30_fbi_results.csv   (experiment 2, consistency check)
  Example_Files/j30opt.sm

Output (Summary_Files/Experiment_3_j30_study/fbi_all26/):
  table8_overall.csv        - overall results (480 projects, gap above CPM and best known BK)
  table9_vs_optimum.csv     - step-by-step comparison with the optimum (360 projects, RS < 1.0),
                              with all computation times from this single run
  table10_per_parameter.csv - gap above CPM before/after FBI per NC, RF, RS level
  tableA1_per_heuristic.csv - results per heuristic
  heatmap_reduction_rs_rf.csv
  summary.txt               - all numbers quoted in sections 4.5-4.9
  fig3_base_gap_vs_reduction.png, fig4_reduction_heatmap_rs_rf.png, fig5_quality_vs_time.png

Definitions
  "FBI" on a heuristic = FBI with the same SGS as its baseline.
  BK (best known) per project = shortest makespan over 65 variants:
      26 baselines + 26 FBI (same SGS) + 13 parallel baselines with serial FBI.
  Iterations = backward-forward cycles run, including the final one without improvement.
"""

from __future__ import annotations

import csv
import re
import statistics
import sys
from collections import defaultdict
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
OUT = BASE / "fbi_all26"
RESULTS = OUT / "j30_fbi_all26_results.csv"
EXP2 = BASE / "fbi" / "j30_fbi_results.csv"
SGS = ("Serial", "Parallel")
HEURISTICS = [(r, s) for r in PRIORITY_RULES for s in SGS]  # order of the study (tie-break for best of 26)

mean = statistics.mean


def gap(ms, ref):
    return (ms - ref) / ref * 100


def load():
    optima = read_optima()
    runs = defaultdict(dict)  # instance -> (rule, sgs, fbi_sgs) -> row
    info = {}
    with RESULTS.open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            inst = r["instance"]
            p = int(re.match(r"j30(\d+)_\d+", inst).group(1))
            nc, rf, rs = parameters(p)
            info[inst] = {"nc": nc, "rf": rf, "rs": rs, "cpm": int(r["cpm"]), "opt": optima[inst]}
            runs[inst][(r["priority_rule"], r["sgs"], r["fbi_sgs"])] = {
                "base": int(r["base_makespan"]), "fbi": int(r["fbi_makespan"]),
                "cycles": int(r["improving_iterations"]) + 1,
                "t_base": float(r["time_base_ms"]), "t_fbi": float(r["time_fbi_ms"]),
            }
    return runs, info


def write_csv(name, rows):
    with (OUT / name).open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def main():
    runs, info = load()
    insts = sorted(runs)
    hard = [i for i in insts if info[i]["rs"] < 1.0]
    lines = [f"Projects: {len(insts)}; runs: {sum(len(v) for v in runs.values())}"]

    def same(i, rule, sgs):  # FBI with the same SGS as the baseline
        return runs[i][(rule, sgs, sgs)]

    # ---------- BK ----------
    bk = {}
    for i in insts:
        cands = []
        for rule, sgs in HEURISTICS:
            x = same(i, rule, sgs)
            cands += [x["base"], x["fbi"]]
            if sgs == "Parallel":
                cands.append(runs[i][(rule, "Parallel", "Serial")]["fbi"])
        bk[i] = min(cands)
        if bk[i] < info[i]["opt"]:
            raise ValueError(f"{i}: schedule shorter than the published optimum")
    lines.append(f"BK equals the optimum in {sum(bk[i] == info[i]['opt'] for i in insts)}/{len(insts)} projects")

    # ---------- Table 8 ----------
    def method_rows(ms_time_list):
        """ms_time_list: list of (instance, makespan, time_ms)."""
        return {
            "gap_cpm": mean(gap(ms, info[i]["cpm"]) for i, ms, _ in ms_time_list),
            "gap_bk": mean(gap(ms, bk[i]) for i, ms, _ in ms_time_list),
            "eq_bk": 100 * mean(ms == bk[i] for i, ms, _ in ms_time_list),
            "eq_cpm": 100 * mean(ms == info[i]["cpm"] for i, ms, _ in ms_time_list),
            "ms": mean(t for _, _, t in ms_time_list),
        }

    def runs_of(sgs, fbi_sgs, which, rules=PRIORITY_RULES):
        out = []
        for i in insts:
            for rule in rules:
                x = runs[i][(rule, sgs, fbi_sgs)]
                if which == "base":
                    out.append((i, x["base"], x["t_base"]))
                else:
                    out.append((i, x["fbi"], x["t_base"] + x["t_fbi"]))
        return out

    multi_base = [(i, min(same(i, r, s)["base"] for r, s in HEURISTICS),
                   sum(same(i, r, s)["t_base"] for r, s in HEURISTICS)) for i in insts]
    multi_fbi = [(i, min(same(i, r, s)["fbi"] for r, s in HEURISTICS),
                  sum(same(i, r, s)["t_base"] + same(i, r, s)["t_fbi"] for r, s in HEURISTICS)) for i in insts]
    t8_spec = [
        ("Baseline, serial (avg. 13 rules)", runs_of("Serial", "Serial", "base")),
        ("FBI, serial (avg. 13 rules)", runs_of("Serial", "Serial", "fbi")),
        ("Baseline, parallel (avg. 13 rules)", runs_of("Parallel", "Parallel", "base")),
        ("FBI, parallel (avg. 13 rules)", runs_of("Parallel", "Parallel", "fbi")),
        ("Parallel baseline + FBI with serial SGS", runs_of("Parallel", "Serial", "fbi")),
        ("Best single rule: LFT parallel", runs_of("Parallel", "Parallel", "base", ["LFT"])),
        ("LFT parallel + FBI", runs_of("Parallel", "Parallel", "fbi", ["LFT"])),
        ("LFT serial", runs_of("Serial", "Serial", "base", ["LFT"])),
        ("LFT serial + FBI", runs_of("Serial", "Serial", "fbi", ["LFT"])),
        ("Multi-pass: best of 26 baselines", multi_base),
        ("Multi-pass: best of 26 FBI", multi_fbi),
    ]
    t8 = []
    for label, data in t8_spec:
        m = method_rows(data)
        t8.append({"method": label, **{k: round(v, 2) for k, v in m.items()}})
    write_csv("table8_overall.csv", t8)
    lines.append("\nTable 8 (480 projects): gap CPM | gap BK | =BK % | =CPM % | ms/project")
    lines += [f"  {t['method']:42} {t['gap_cpm']:6.2f} {t['gap_bk']:6.2f} {t['eq_bk']:6.1f} "
              f"{t['eq_cpm']:6.1f} {t['ms']:8.2f}" for t in t8]

    # ---------- Per heuristic (Table A1) ----------
    per_h = []
    for rule, sgs in HEURISTICS:
        xs = [(i, same(i, rule, sgs)) for i in insts]
        b = mean(gap(x["base"], info[i]["cpm"]) for i, x in xs)
        f_ = mean(gap(x["fbi"], info[i]["cpm"]) for i, x in xs)
        per_h.append({"rule": rule, "sgs": sgs, "base_gap": b, "fbi_gap": f_, "reduction": b - f_,
                      "improved_pct": 100 * mean(x["fbi"] < x["base"] for _, x in xs),
                      "avg_iter": mean(x["cycles"] for _, x in xs)})
    for key, rank_key in (("base_gap", "base_rank"), ("fbi_gap", "fbi_rank")):
        for rank, h in enumerate(sorted(per_h, key=lambda h: h[key]), start=1):
            h[rank_key] = rank
    per_h.sort(key=lambda h: h["base_gap"])
    write_csv("tableA1_per_heuristic.csv", [
        {k: (round(v, 2) if isinstance(v, float) else v) for k, v in h.items()} for h in per_h])
    lines.append("\nTable A1: rule sgs | base gap | FBI gap | red. | improved % | iter | base rank | FBI rank")
    lines += [f"  {h['rule']:5} {h['sgs']:8} {h['base_gap']:6.2f} {h['fbi_gap']:6.2f} {h['reduction']:6.2f} "
              f"{h['improved_pct']:5.1f} {h['avg_iter']:5.2f} {h['base_rank']:3} {h['fbi_rank']:3}" for h in per_h]

    # ---------- Section 4.5 statistics ----------
    same_runs = [(i, same(i, r, s)) for i in insts for r, s in HEURISTICS]
    improved = [x for _, x in same_runs if x["fbi"] < x["base"]]
    lines.append("\nSection 4.5 (FBI with same SGS, 12,480 runs):")
    lines.append(f"  runs improved: {100 * len(improved) / len(same_runs):.1f}%")
    lines.append(f"  avg. makespan reduction when improved: "
                 f"{mean((x['base'] - x['fbi']) / x['base'] * 100 for x in improved):.2f}%")
    lines.append(f"  runs longer than baseline: {sum(x['fbi'] > x['base'] for _, x in same_runs)}")
    lines.append(f"  runs with <= 2 iterations: {100 * mean(x['cycles'] <= 2 for _, x in same_runs):.1f}%; "
                 f"max iterations: {max(x['cycles'] for _, x in same_runs)}")
    bg = [h["base_gap"] for h in per_h]
    rd = [h["reduction"] for h in per_h]
    lines.append(f"  correlation base gap vs reduction (26 heuristics): r = {statistics.correlation(bg, rd):.2f}")
    lines.append(f"  spread best-worst heuristic: base {max(bg) - min(bg):.2f} pp, "
                 f"FBI {max(h['fbi_gap'] for h in per_h) - min(h['fbi_gap'] for h in per_h):.2f} pp")
    par_ranks = [h["fbi_rank"] for h in per_h if h["sgs"] == "Parallel"]
    ser_ranks = [h["fbi_rank"] for h in per_h if h["sgs"] == "Serial"]
    lines.append(f"  after FBI: worst parallel rank {max(par_ranks)}, best serial rank {min(ser_ranks)}")
    top3 = sorted(per_h, key=lambda h: h["fbi_rank"])[:3]
    lines.append("  FBI top 3: " + ", ".join(f"{h['rule']}-{h['sgs']}" for h in top3))
    for label, sel in (("serial", [x for (i, x), (r, s) in zip(same_runs, HEURISTICS * len(insts)) if s == "Serial"]),
                       ("parallel", [x for (i, x), (r, s) in zip(same_runs, HEURISTICS * len(insts)) if s == "Parallel"]),
                       ("LFT parallel", [same(i, "LFT", "Parallel") for i in insts])):
        p = wilcoxon([x["base"] for x in sel], [x["fbi"] for x in sel]).pvalue
        lines.append(f"  Wilcoxon {label}: p = {p:.3g} (n = {len(sel)})")
    # serial FBI on parallel baselines vs parallel FBI, per run
    pairs = [(runs[i][(r, "Parallel", "Serial")]["fbi"], runs[i][(r, "Parallel", "Parallel")]["fbi"])
             for i in insts for r in PRIORITY_RULES]
    lines.append(f"  parallel baselines: serial FBI shorter in {sum(a < b for a, b in pairs)}, "
                 f"parallel FBI shorter in {sum(b < a for a, b in pairs)}, equal in {sum(a == b for a, b in pairs)} "
                 f"of {len(pairs)} runs")

    # ---------- Table 10 + heatmap ----------
    t10 = []
    for name, key, values in (("RS", "rs", RS_VALUES), ("RF", "rf", RF_VALUES), ("NC", "nc", NC_VALUES)):
        for v in values:
            sel = [(i, x) for i, x in same_runs if info[i][key] == v]
            b = mean(gap(x["base"], info[i]["cpm"]) for i, x in sel)
            f_ = mean(gap(x["fbi"], info[i]["cpm"]) for i, x in sel)
            t10.append({"parameter": name, "level": v, "base_gap": round(b, 2), "fbi_gap": round(f_, 2),
                        "reduction_pp": round(b - f_, 2),
                        "improved_pct": round(100 * mean(x["fbi"] < x["base"] for _, x in sel), 1)})
    write_csv("table10_per_parameter.csv", t10)
    lines.append("\nTable 10: parameter level | base gap | FBI gap | reduction | improved %")
    lines += [f"  {t['parameter']} {t['level']:5} {t['base_gap']:6.2f} {t['fbi_gap']:6.2f} "
              f"{t['reduction_pp']:6.2f} {t['improved_pct']:5.1f}" for t in t10]

    heat = []
    for rf in RF_VALUES:
        row = []
        for rs in RS_VALUES:
            sel = [(i, x) for i, x in same_runs if info[i]["rf"] == rf and info[i]["rs"] == rs]
            row.append(mean(gap(x["base"], info[i]["cpm"]) - gap(x["fbi"], info[i]["cpm"]) for i, x in sel))
        heat.append(row)
    write_csv("heatmap_reduction_rs_rf.csv", [
        {"RF": rf, **{f"RS={rs}": round(heat[a][b], 2) for b, rs in enumerate(RS_VALUES)}}
        for a, rf in enumerate(RF_VALUES)])
    mx = max((heat[a][b], RF_VALUES[a], RS_VALUES[b]) for a in range(4) for b in range(4))
    lines.append(f"  heatmap max: {mx[0]:.2f} pp at RF {mx[1]}, RS {mx[2]}")

    # ---------- Table 9 (vs. optimum, 360 projects, times from this run) ----------
    def first_best(i):
        return min(HEURISTICS, key=lambda h: same(i, *h)["base"])  # min keeps the first on a tie

    def t26(i):
        return sum(same(i, r, s)["t_base"] for r, s in HEURISTICS)

    t9_spec = {
        "Best single rule (LFT-Parallel)": lambda i: (same(i, "LFT", "Parallel")["base"], same(i, "LFT", "Parallel")["t_base"]),
        "Best of 26 combinations": lambda i: (same(i, *first_best(i))["base"], t26(i)),
        "+ FBI serial (our improvement)": lambda i: (runs[i][(*first_best(i), "Serial")]["fbi"],
                                                     t26(i) + runs[i][(*first_best(i), "Serial")]["t_fbi"]),
        "+ FBI parallel (control)": lambda i: (runs[i][(*first_best(i), "Parallel")]["fbi"],
                                               t26(i) + runs[i][(*first_best(i), "Parallel")]["t_fbi"]),
        "FBI serial on all 26, best kept": lambda i: (min(runs[i][(r, s, "Serial")]["fbi"] for r, s in HEURISTICS),
                                                      t26(i) + sum(runs[i][(r, s, "Serial")]["t_fbi"] for r, s in HEURISTICS)),
        "FBI parallel on all 26, best kept": lambda i: (min(runs[i][(r, s, "Parallel")]["fbi"] for r, s in HEURISTICS),
                                                        t26(i) + sum(runs[i][(r, s, "Parallel")]["t_fbi"] for r, s in HEURISTICS)),
    }
    t9 = []
    for label, fn in t9_spec.items():
        vals = {i: fn(i) for i in insts}
        t9.append({"method": label,
                   "avg_dev_from_opt_pct": round(mean(gap(vals[i][0], info[i]["opt"]) for i in hard), 2),
                   "pct_projects_optimal": round(100 * mean(vals[i][0] == info[i]["opt"] for i in hard), 1),
                   "avg_time_ms": round(mean(vals[i][1] for i in hard), 1),
                   "avg_dev_all480_pct": round(mean(gap(vals[i][0], info[i]["opt"]) for i in insts), 2)})
        t9[-1]["_vals"] = vals
    lines.append("\nTable 9 (360 projects, vs. optimum; times from this run):")
    lines += [f"  {t['method']:36} {t['avg_dev_from_opt_pct']:5.2f}% opt {t['pct_projects_optimal']:5.1f}% "
              f"{t['avg_time_ms']:7.1f} ms (all 480: {t['avg_dev_all480_pct']:.2f}%)" for t in t9]

    # consistency with experiment 2 (same FBI code, so makespans must be identical)
    exp2_cols = ["baseline_makespan", "best26_makespan", "fbi_serial_makespan", "fbi_parallel_makespan",
                 "fbi_serial_all26_makespan", "fbi_parallel_all26_makespan"]
    mismatches = 0
    with EXP2.open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            for col, t in zip(exp2_cols, t9):
                mismatches += int(r[col]) != t["_vals"][r["instance"]][0]
    lines.append(f"  consistency with experiment 2: {mismatches} makespan mismatches")
    write_csv("table9_vs_optimum.csv", [{k: v for k, v in t.items() if k != "_vals"} for t in t9])

    (OUT / "summary.txt").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))

    # ---------- Figure 3: base gap vs. reduction ----------
    fig, ax = plt.subplots(figsize=(7, 4.6))
    style(ax)
    for color, sgs in zip(SERIES[:2], SGS):
        hs = [h for h in per_h if h["sgs"] == sgs]
        ax.scatter([h["base_gap"] for h in hs], [h["reduction"] for h in hs], s=46, color=color,
                   edgecolor="#fcfcfb", linewidth=1.5, label=f"{sgs} SGS", zorder=3)
    for h in per_h:
        if h["rule"] in ("SPT", "LFT", "LST") or h["reduction"] == max(rd):
            ax.annotate(f"{h['rule']}-{h['sgs'][0]}", (h["base_gap"], h["reduction"]),
                        textcoords="offset points", xytext=(6, -3), fontsize=8, color=INK2)
    ax.set_xlabel("Baseline gap above CPM (%)", color=INK2, fontsize=9)
    ax.set_ylabel("Reduction by FBI (percentage points)", color=INK2, fontsize=9)
    ax.set_title(f"r = {statistics.correlation(bg, rd):.2f}", color=INK, fontsize=10, loc="left")
    ax.legend(frameon=False, fontsize=9)
    fig.tight_layout()
    fig.savefig(OUT / "fig3_base_gap_vs_reduction.png", dpi=200, facecolor="#fcfcfb")
    plt.close(fig)

    # ---------- Figure 4: heatmap of the reduction ----------
    from matplotlib.colors import LinearSegmentedColormap
    cmap = LinearSegmentedColormap.from_list("blue", ["#f0efec", "#9ec5f4", "#3987e5", "#1c5cab", "#0d366b"])
    fig, ax = plt.subplots(figsize=(6, 4.6))
    vmax = max(max(r) for r in heat)
    im = ax.imshow(heat, cmap=cmap, vmin=0, vmax=vmax, origin="lower", aspect="auto")
    ax.set_xticks(range(4), [str(v) for v in RS_VALUES])
    ax.set_yticks(range(4), [f"{v:.2f}" for v in RF_VALUES])
    ax.set_xlabel("RS (resource strength, low = scarce)", color=INK2, fontsize=9)
    ax.set_ylabel("RF (resource factor)", color=INK2, fontsize=9)
    ax.set_title("Gap reduction by FBI (pp), avg. of 26 heuristics", color=INK, fontsize=10, loc="left")
    for a in range(4):
        for b in range(4):
            v = heat[a][b]
            ax.text(b, a, f"{v:.1f}", ha="center", va="center", fontsize=10,
                    color="#fcfcfb" if v > 0.55 * vmax else INK)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.tick_params(colors=INK2, length=0)
    cb = fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    cb.outline.set_visible(False)
    cb.ax.tick_params(colors=INK2, labelsize=8)
    fig.tight_layout()
    fig.savefig(OUT / "fig4_reduction_heatmap_rs_rf.png", dpi=200, facecolor="#fcfcfb")
    plt.close(fig)

    # ---------- Figure 5: quality vs. computation time ----------
    fig, ax = plt.subplots(figsize=(7.5, 4.8))
    style(ax)
    for color, sgs in zip(SERIES[:2], SGS):
        for k, (rule, s) in enumerate(h for h in HEURISTICS if h[1] == sgs):
            xs = [same(i, rule, s) for i in insts]
            t_b = mean(x["t_base"] for x in xs)
            t_f = mean(x["t_base"] + x["t_fbi"] for x in xs)
            h = next(h for h in per_h if (h["rule"], h["sgs"]) == (rule, s))
            ax.annotate("", xy=(t_f, h["fbi_gap"]), xytext=(t_b, h["base_gap"]),
                        arrowprops={"arrowstyle": "->", "color": color, "alpha": 0.45, "lw": 1})
            ax.scatter([t_b], [h["base_gap"]], s=22, facecolor="#fcfcfb", edgecolor=color, linewidth=1.3, zorder=3,
                       label=f"{sgs} baseline" if k == 0 else None)
            ax.scatter([t_f], [h["fbi_gap"]], s=26, color=color, edgecolor="#fcfcfb", linewidth=1, zorder=3,
                       label=f"{sgs} + FBI" if k == 0 else None)
    for t, label in ((t8[9], "Best of 26 baselines"), (t8[10], "Best of 26 FBI")):
        ax.scatter([t["ms"]], [t["gap_cpm"]], marker="D", s=40, color=INK, zorder=3)
        ax.annotate(label, (t["ms"], t["gap_cpm"]), textcoords="offset points", xytext=(-8, 8),
                    ha="right", fontsize=8, color=INK2)
    ax.set_xscale("log")
    ax.set_xlabel("Computation time per project (ms, log scale)", color=INK2, fontsize=9)
    ax.set_ylabel("Gap above CPM (%)", color=INK2, fontsize=9)
    ax.legend(frameon=False, fontsize=8, loc="upper right", ncol=2)
    fig.tight_layout()
    fig.savefig(OUT / "fig5_quality_vs_time.png", dpi=200, facecolor="#fcfcfb")
    plt.close(fig)
    print(f"\nSaved to {OUT}")


if __name__ == "__main__":
    main()
