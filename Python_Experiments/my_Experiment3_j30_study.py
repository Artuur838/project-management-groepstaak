"""Evaluate ProPy Experiment 3 priority rules on all PSPLIB j30 instances."""

from __future__ import annotations

import csv
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from Python_Modules.my_CPM_Scheduler import (  # noqa: E402
    calculate_critical_path,
    create_activity_network_dependencies,
)
from Python_Modules.my_Project_Data import (  # noqa: E402
    add_dummy_nodes_to_project_data,
    read_patterson_file,
)
from Python_Modules.my_RCP_Scheduler import (  # noqa: E402
    create_priority_list,
    parallel_sgs,
    serial_sgs,
)


PRIORITY_RULES = [
    "SPT",
    "LPT",
    "MIS",
    "MTS",
    "LNRJ",
    "GRPW",
    "EST",
    "EFT",
    "LST",
    "LFT",
    "MSLK",
    "GRWC",
    "GCRWC",
]
SCHEDULE_GENERATION_SCHEMES = {
    "Serial": serial_sgs,
    "Parallel": parallel_sgs,
}
EXPECTED_INSTANCE_COUNT = 480
DATA_DIRECTORY = PROJECT_ROOT / "Example_Files" / "j30_rcp"
OUTPUT_DIRECTORY = PROJECT_ROOT / "Summary_Files" / "Experiment_3_j30_study"


def _load_project(instance_path: Path):
    (
        _,
        activity_set,
        successors_list,
        activity_names,
        resource_requirements,
        resource_availability,
        _,
    ) = read_patterson_file(str(instance_path))
    add_dummy_nodes_to_project_data(
        activity_set,
        activity_names,
        sul=successors_list,
        rr=resource_requirements,
    )
    dependencies = create_activity_network_dependencies(
        {}, successors_list, activity_names, debugInfo=False
    )
    return (
        activity_set,
        activity_names,
        dependencies,
        resource_requirements,
        resource_availability,
    )


def _write_csv(path: Path, fieldnames: list[str], rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def run_experiment() -> list[dict]:
    instance_paths = sorted(DATA_DIRECTORY.glob("j*.rcp"))
    if len(instance_paths) != EXPECTED_INSTANCE_COUNT:
        raise RuntimeError(
            f"Expected {EXPECTED_INSTANCE_COUNT} PSPLIB j30 .rcp files in "
            f"{DATA_DIRECTORY}, found {len(instance_paths)}."
        )

    results = []
    for index, instance_path in enumerate(instance_paths, start=1):
        (
            activity_set,
            activity_names,
            dependencies,
            resource_requirements,
            resource_availability,
        ) = _load_project(instance_path)
        _, cpm_duration, _, _ = calculate_critical_path(
            activity_set, dependencies, activity_names, False
        )
        if cpm_duration <= 0:
            raise ValueError(f"Invalid CPM duration for {instance_path.name}")

        for rule in PRIORITY_RULES:
            priority_list = create_priority_list(
                rule,
                activity_names,
                activity_set,
                dependencies,
                resource_requirements,
                debugInfo=False,
            )
            for sgs_name, scheduler in SCHEDULE_GENERATION_SCHEMES.items():
                schedule_result = scheduler(
                    activity_names,
                    activity_set,
                    dependencies,
                    resource_requirements,
                    resource_availability,
                    priority_list,
                    debugInfo=False,
                )
                makespan = schedule_result[0]
                results.append(
                    {
                        "instance": instance_path.stem,
                        "priority_rule": rule,
                        "sgs": sgs_name,
                        "makespan": makespan,
                        "cpm_lower_bound": cpm_duration,
                        "cpm_relative_gap_percent": (
                            (makespan - cpm_duration) / cpm_duration * 100
                        ),
                    }
                )

        if index % 40 == 0 or index == len(instance_paths):
            print(f"Processed {index}/{len(instance_paths)} instances")

    best_makespan_by_instance = {}
    for row in results:
        instance = row["instance"]
        best_makespan_by_instance[instance] = min(
            best_makespan_by_instance.get(instance, row["makespan"]),
            row["makespan"],
        )
    for row in results:
        row["best_among_tested"] = int(
            row["makespan"] == best_makespan_by_instance[row["instance"]]
        )
    return results


def main() -> None:
    OUTPUT_DIRECTORY.mkdir(parents=True, exist_ok=True)
    results = run_experiment()

    _write_csv(
        OUTPUT_DIRECTORY / "j30_all_results.csv",
        [
            "instance",
            "priority_rule",
            "sgs",
            "makespan",
            "cpm_lower_bound",
            "cpm_relative_gap_percent",
            "best_among_tested",
        ],
        results,
    )
    print(f"Saved {len(results)} rows to: {OUTPUT_DIRECTORY / 'j30_all_results.csv'}")


if __name__ == "__main__":
    main()
