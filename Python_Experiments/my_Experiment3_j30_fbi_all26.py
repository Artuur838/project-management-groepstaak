"""FBI experiment 1: forward-backward improvement on all 26 heuristics of experiment 3.

For every PSPLIB J30 project and every one of the 26 baseline heuristics
(13 priority rules x serial/parallel SGS), the baseline schedule is improved with
forward-backward improvement (FBI) twice:
  - with the serial SGS   (backward_serial_sgs + serial_sgs)
  - with the parallel SGS (backward_parallel_sgs + parallel_sgs, only strictly
    shorter schedules are accepted)
The FBI loop itself is the one of my_Experiment3_j30_fbi.py (experiment 2), so the
best-of-26 rows of experiment 2 can be reproduced from this run.

Every baseline and every FBI schedule is checked independently of ProPy
(durations, precedences, resource use per time unit, makespan).
Computation times of all methods are measured in this single run.

Output: Summary_Files/Experiment_3_j30_study/fbi_all26/j30_fbi_all26_results.csv
        (one row per project x heuristic x FBI-SGS = 480 x 26 x 2 = 24,960 rows)
Analysis: my_Experiment3_j30_fbi_all26_analysis.py
"""

from __future__ import annotations

import csv
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from Python_Experiments.my_Experiment3_j30_fbi import forward_backward_improvement  # noqa: E402
from Python_Experiments.my_Experiment3_j30_study import (  # noqa: E402
    DATA_DIRECTORY,
    EXPECTED_INSTANCE_COUNT,
    PRIORITY_RULES,
    SCHEDULE_GENERATION_SCHEMES,
    _load_project,
)
from Python_Modules.my_CPM_Scheduler import calculate_critical_path  # noqa: E402
from Python_Modules.my_RCP_Scheduler import create_priority_list  # noqa: E402

OUTPUT_DIRECTORY = PROJECT_ROOT / "Summary_Files" / "Experiment_3_j30_study" / "fbi_all26"
FBI_VARIANTS = ("serial", "parallel")


def check_schedule(schedule, makespan, activity_set, deps, rr, ra) -> None:
    """Independent feasibility check (does not use any ProPy scheduling code)."""
    start = {a: v[0][3] for a, v in schedule.items()}
    end = {a: v[0][4] for a, v in schedule.items()}
    if set(start) != set(activity_set):
        raise AssertionError("schedule does not contain every activity")
    for a, (duration, _) in activity_set.items():
        if start[a] < 0 or end[a] - start[a] != duration:
            raise AssertionError(f"activity {a}: wrong start or duration")
        for p in deps.get(a, ([], []))[0]:
            if end[p] > start[a]:
                raise AssertionError(f"precedence {p} -> {a} violated")
    if max(end.values()) != makespan:
        raise AssertionError("reported makespan differs from the schedule")
    for t in range(makespan):
        active = [a for a in activity_set if start[a] <= t < end[a]]
        for i, r in enumerate(ra):
            if sum(rr[a][i] for a in active) > ra[r]:
                raise AssertionError(f"resource {r} over capacity at t={t}")


def run_instance(path: Path) -> list[dict]:
    project = _load_project(path)
    activity_set, names, deps, rr, ra = project
    _, cpm, _, _ = calculate_critical_path(activity_set, deps, names, False)
    rows = []
    for rule in PRIORITY_RULES:
        t0 = time.perf_counter()
        priority_list = create_priority_list(rule, names, activity_set, deps, rr, debugInfo=False)
        t_priority = time.perf_counter() - t0
        for sgs_name, scheduler in SCHEDULE_GENERATION_SCHEMES.items():
            t0 = time.perf_counter()
            base = scheduler(names, activity_set, deps, rr, ra, priority_list, debugInfo=False)
            t_base = t_priority + time.perf_counter() - t0
            base_ms, base_schedule = base[0], base[2]
            check_schedule(base_schedule, base_ms, activity_set, deps, rr, ra)
            for fbi_sgs in FBI_VARIANTS:
                t0 = time.perf_counter()
                res = forward_backward_improvement(fbi_sgs, project, base_schedule, base_ms)
                t_fbi = time.perf_counter() - t0
                check_schedule(res["schedule"], res["makespan"], activity_set, deps, rr, ra)
                if res["makespan"] > base_ms:
                    raise AssertionError("FBI ended worse than its baseline")
                rows.append({
                    "instance": path.stem,
                    "priority_rule": rule,
                    "sgs": sgs_name,
                    "fbi_sgs": fbi_sgs.capitalize(),
                    "cpm": cpm,
                    "base_makespan": base_ms,
                    "fbi_makespan": res["makespan"],
                    "improving_iterations": res["iterations"],
                    "worse_passes": res["worse_passes"],
                    "time_base_ms": t_base * 1000,
                    "time_fbi_ms": t_fbi * 1000,
                })
    return rows


def main() -> None:
    paths = sorted(DATA_DIRECTORY.glob("j*.rcp"))
    if len(paths) != EXPECTED_INSTANCE_COUNT:
        raise RuntimeError(f"Expected {EXPECTED_INSTANCE_COUNT} .rcp files, found {len(paths)}")
    OUTPUT_DIRECTORY.mkdir(parents=True, exist_ok=True)
    rows = []
    for index, path in enumerate(paths, start=1):
        rows.extend(run_instance(path))
        if index % 40 == 0 or index == len(paths):
            print(f"Processed {index}/{len(paths)} instances", flush=True)
    out = OUTPUT_DIRECTORY / "j30_fbi_all26_results.csv"
    with out.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    schedules = len(rows) // 2 + len(rows)  # baselines + FBI schedules
    print(f"All {schedules} schedules passed the feasibility check.")
    print(f"Saved {len(rows)} rows to {out}")


if __name__ == "__main__":
    main()
