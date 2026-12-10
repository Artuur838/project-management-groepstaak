"""Extension of FBI: mixed forward-backward improvement (mixed FBI).

Standard FBI (my_Experiment3_j30_fbi.py) uses one schedule generation scheme (SGS) for
every pass: either all passes are serial or all are parallel. Mixed FBI lets every
iteration choose: the backward pass is run with both the serial and the parallel SGS,
each backward schedule is scheduled forward with both SGSs, and the shortest of the four
schedules is kept (serial/serial, serial/parallel, parallel/serial, parallel/parallel,
written as backward/forward). As in standard FBI, a new schedule is only accepted when it
is strictly shorter, so mixed FBI never ends worse than its baseline.

Switching between schemes is possible because every pass rebuilds the schedule from a
priority list taken from the previous schedule (finish times for the backward pass, start
times for the forward pass); the SGS only decides how this order becomes a schedule.

For comparison, standard FBI (same SGS as the baseline, and serial FBI) and the best fixed
combination (backward parallel + forward serial) are run in the same loop, so that all
computation times come from one run on one computer. The standard FBI makespans must equal
those of my_Experiment3_j30_fbi_all26.py (checked in the analysis).

For every PSPLIB J30 project and every one of the 26 baseline heuristics:
  - baseline schedule (13 priority rules x serial/parallel SGS, as in experiment 3)
  - standard FBI on the baseline (same SGS, and serial)
  - mixed FBI on the baseline
  - fixed parallel/serial FBI on the baseline
Every schedule is checked independently of ProPy (check_schedule of the all26 script).

Output: Summary_Files/Experiment_3_j30_study/fbi_mixed/j30_fbi_mixed_results.csv
        (one row per project x heuristic = 480 x 26 = 12,480 rows)
Analysis: my_Experiment3_j30_fbi_mixed_analysis.py
"""

from __future__ import annotations

import csv
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from Python_Experiments.my_Experiment3_j30_fbi import (  # noqa: E402
    MAX_ITERATIONS,
    _backward,
    _forward,
    _start_end,
    forward_backward_improvement,
)
from Python_Experiments.my_Experiment3_j30_fbi_all26 import check_schedule  # noqa: E402
from Python_Experiments.my_Experiment3_j30_study import (  # noqa: E402
    DATA_DIRECTORY,
    EXPECTED_INSTANCE_COUNT,
    PRIORITY_RULES,
    SCHEDULE_GENERATION_SCHEMES,
    _load_project,
)
from Python_Modules.my_RCP_Scheduler import create_priority_list  # noqa: E402

OUTPUT_DIRECTORY = PROJECT_ROOT / "Summary_Files" / "Experiment_3_j30_study" / "fbi_mixed"
VARIANTS = ("serial", "parallel")
# All backward/forward combinations, in a fixed order (the first one wins on a tie)
COMBINATIONS = [(b, f) for b in VARIANTS for f in VARIANTS]


def mixed_fbi(project, schedule, makespan, combinations=COMBINATIONS):
    """Forward-backward improvement in which every iteration tries the given
    backward/forward SGS combinations and keeps the shortest schedule.

    With combinations=[("parallel", "serial")] this is FBI with a fixed combination.

    Returns a dict with the final makespan and schedule, the number of iterations
    (backward-forward cycles, including the final one without improvement) and how
    often each combination produced an accepted (strictly shorter) schedule."""
    iterations = 0
    used = {f"{b}/{f}": 0 for b, f in combinations}
    for _ in range(MAX_ITERATIONS):
        iterations += 1
        _, end = _start_end(schedule)
        best = None  # (makespan, schedule, combination)
        backward_starts = {}
        for b, f in combinations:
            if b not in backward_starts:  # one backward pass per SGS
                backward_starts[b] = _backward(b, project, end, makespan)[1]
            new_ms, new_schedule = _forward(f, project, backward_starts[b])
            if best is None or new_ms < best[0]:
                best = (new_ms, new_schedule, f"{b}/{f}")
        if best[0] < makespan:
            makespan, schedule = best[0], best[1]
            used[best[2]] += 1
        else:
            break
    return {"makespan": makespan, "schedule": schedule, "iterations": iterations, "used": used}


def run_instance(path: Path) -> list[dict]:
    project = _load_project(path)
    activity_set, names, deps, rr, ra = project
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

            # standard FBI (same code as experiment 1), timed in this run
            same = "serial" if sgs_name == "Serial" else "parallel"
            t0 = time.perf_counter()
            std = forward_backward_improvement(same, project, base_schedule, base_ms)
            t_std = time.perf_counter() - t0
            if same == "serial":
                std_serial, t_std_serial = std, t_std
            else:
                t0 = time.perf_counter()
                std_serial = forward_backward_improvement("serial", project, base_schedule, base_ms)
                t_std_serial = time.perf_counter() - t0

            t0 = time.perf_counter()
            mixed = mixed_fbi(project, base_schedule, base_ms)
            t_mixed = time.perf_counter() - t0
            check_schedule(mixed["schedule"], mixed["makespan"], activity_set, deps, rr, ra)

            t0 = time.perf_counter()
            fixed = mixed_fbi(project, base_schedule, base_ms, combinations=[("parallel", "serial")])
            t_fixed = time.perf_counter() - t0
            check_schedule(fixed["schedule"], fixed["makespan"], activity_set, deps, rr, ra)

            if mixed["makespan"] > base_ms or fixed["makespan"] > base_ms:
                raise AssertionError("FBI ended worse than its baseline")
            rows.append({
                "instance": path.stem,
                "priority_rule": rule,
                "sgs": sgs_name,
                "base_makespan": base_ms,
                "std_makespan": std["makespan"],
                "std_serial_makespan": std_serial["makespan"],
                "mixed_makespan": mixed["makespan"],
                "mixed_iterations": mixed["iterations"],
                **{f"used_{k.replace('/', '_')}": v for k, v in mixed["used"].items()},
                "fixed_ps_makespan": fixed["makespan"],
                "fixed_ps_iterations": fixed["iterations"],
                "time_base_ms": t_base * 1000,
                "time_std_ms": t_std * 1000,
                "time_std_serial_ms": t_std_serial * 1000,
                "time_mixed_ms": t_mixed * 1000,
                "time_fixed_ps_ms": t_fixed * 1000,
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
    out = OUTPUT_DIRECTORY / "j30_fbi_mixed_results.csv"
    with out.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    print(f"All {3 * len(rows)} baseline, mixed and fixed schedules passed the feasibility check.")
    print(f"Saved {len(rows)} rows to {out}")


if __name__ == "__main__":
    main()
