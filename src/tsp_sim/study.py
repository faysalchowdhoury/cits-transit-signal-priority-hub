"""Scenario comparison, priority-setting sweep and emergency-preemption check."""
import csv
import json
import math
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path

import numpy as np

from .config import SCENARIOS, load_base, load_scenario
from .corridor import simulate

EARLY_S, LATE_S = 60, 120  # on-time window at the corridor exit
T_975 = {2: 12.706, 3: 4.303, 4: 3.182, 5: 2.776, 10: 2.262, 20: 2.093, 30: 2.045}
METRICS = ("bus_travel_time_s", "bus_signal_delay_s", "bus_stops", "cross_delay_s_per_veh",
           "main_delay_s_per_veh", "person_delay_h", "ev_signal_delay_s", "on_time_pct",
           "early_pct", "late_pct",
           "schedule_dev_sd_s", "extensions", "truncations", "preemptions")

# (label, family, overrides of the active scenario)
SWEEP = [
    *[(f"Ext {s} s", "extension", {"max_extension_s": s, "max_truncation_s": 0}) for s in (5, 10, 15)],
    *[(f"Trunc {s} s", "truncation", {"max_extension_s": 0, "max_truncation_s": s}) for s in (5, 10, 15)],
    *[(f"Both {s} s", "both", {"max_extension_s": s, "max_truncation_s": s}) for s in (5, 10, 15)],
    *[(f"Late-only {s} s", "conditional",
       {"max_extension_s": s, "max_truncation_s": s, "lateness_threshold_s": 30}) for s in (10, 15)],
    *[(f"No lockout {s} s", "no_lockout",
       {"max_extension_s": s, "max_truncation_s": s, "lockout_cycles": 0}) for s in (10, 15)],
    ("Offsets only", "passive", {"main_green_shift_s": 0}),
    ("Split only", "passive", {"progression": "traffic"}),
    ("Offsets + split", "passive", {}),
]
DWELL_SD_S = (7, 15, 25)


def ci95(values):
    """Mean and half-width of the 95% interval."""
    a = np.asarray([v for v in values if not math.isnan(v)], dtype=float)
    if a.size < 2:
        return float(a.mean()), 0.0
    t = T_975.get(a.size, 1.96)
    return float(a.mean()), float(t * a.std(ddof=1) / math.sqrt(a.size))


def _job(args):
    base, scenario, period, seed = args
    return simulate(base, scenario, period, seed)


def run_many(pool, base, scenario, period, seeds):
    return list(pool.map(_job, [(base, scenario, period, s) for s in seeds]))


def add_adherence(rows, reference):
    """Timetable = mean No-TSP running time for that period and direction."""
    running = {}
    for r in reference:
        for d, value in r["bus_running"]:
            running.setdefault(d, []).append(value)
    timetable = {d: float(np.mean(v)) for d, v in running.items()}
    for r in rows:
        dev = [value - timetable[d] for d, value in r["bus_running"]]
        r["on_time_pct"] = 100 * float(np.mean([-EARLY_S <= x <= LATE_S for x in dev]))
        r["early_pct"] = 100 * float(np.mean([x < -EARLY_S for x in dev]))
        r["late_pct"] = 100 * float(np.mean([x > LATE_S for x in dev]))
        r["schedule_dev_sd_s"] = float(np.std(dev, ddof=1))


def run_study(out: Path, seeds: int | None = None, workers: int | None = None) -> dict:
    base = load_base()
    seed_list = list(range(1, (seeds or base["simulation"]["seeds"]) + 1))
    scenarios = {name: load_scenario(name) for name in SCENARIOS}
    active = scenarios["active_tsp"]
    out.mkdir(parents=True, exist_ok=True)
    runs, summary, sweep_rows, ev_rows = [], [], [], []
    with ProcessPoolExecutor(max_workers=workers) as pool:
        reference = {}
        for period in base["periods"]:
            results = {n: run_many(pool, base, s, period, seed_list) for n, s in scenarios.items()}
            reference[period] = results["no_tsp"]
            for name, rows in results.items():
                add_adherence(rows, reference[period])
                for seed, r in zip(seed_list, rows):
                    runs.append({"seed": seed, **{k: v for k, v in r.items() if k != "bus_running"}})
                for metric in METRICS:
                    mean, half = ci95([r[metric] for r in rows])
                    diff, diff_half = ci95(
                        [r[metric] - b[metric] for r, b in zip(rows, results["no_tsp"])])
                    summary.append({"period": period, "scenario": name, "metric": metric,
                                    "mean": mean, "ci95": half,
                                    "diff_vs_no_tsp": diff, "diff_ci95": diff_half})
            silent = run_many(pool, base, replace(scenarios["no_tsp"], preemption=False),
                              period, seed_list)
            for seed, on, off in zip(seed_list, results["no_tsp"], silent):
                ev_rows.append({"period": period, "seed": seed,
                                "ev_delay_preemption_s": on["ev_signal_delay_s"],
                                "ev_delay_none_s": off["ev_signal_delay_s"],
                                "cross_delay_preemption_s": on["cross_delay_s_per_veh"],
                                "cross_delay_none_s": off["cross_delay_s_per_veh"]})
        for label, family, overrides in SWEEP:
            saved, added, main_added = [], [], []
            parent = scenarios["passive_tsp"] if family == "passive" else active
            for period in base["periods"]:
                rows = run_many(pool, base, replace(parent, **overrides), period, seed_list)
                saved.append([b["bus_travel_time_s"] - r["bus_travel_time_s"]
                              for r, b in zip(rows, reference[period])])
                added.append([r["cross_delay_s_per_veh"] - b["cross_delay_s_per_veh"]
                              for r, b in zip(rows, reference[period])])
                main_added.append([r["main_delay_s_per_veh"] - b["main_delay_s_per_veh"]
                                   for r, b in zip(rows, reference[period])])
            s_mean, s_half = ci95(np.mean(saved, axis=0))
            a_mean, a_half = ci95(np.mean(added, axis=0))
            sweep_rows.append({"label": label, "family": family,
                               "bus_time_saved_s": s_mean, "saved_ci95": s_half,
                               "cross_delay_added_s": a_mean, "added_ci95": a_half,
                               "main_delay_added_s": ci95(np.mean(main_added, axis=0))[0]})
        dwell_rows = []
        offsets_only = replace(scenarios["passive_tsp"], main_green_shift_s=0)
        for sd in DWELL_SD_S:
            varied = {**base, "transit": {**base["transit"], "dwell_sd_s": sd}}
            saved = {"offsets_only": [], "active": []}
            for period in base["periods"]:
                none = run_many(pool, varied, scenarios["no_tsp"], period, seed_list)
                for key, scenario in (("offsets_only", offsets_only), ("active", active)):
                    rows = run_many(pool, varied, scenario, period, seed_list)
                    saved[key].append([b["bus_travel_time_s"] - r["bus_travel_time_s"]
                                       for r, b in zip(rows, none)])
            for key, values in saved.items():
                mean, half = ci95(np.mean(values, axis=0))
                dwell_rows.append({"dwell_sd_s": sd, "strategy": key,
                                   "bus_time_saved_s": mean, "ci95": half})
    for name, rows in (("dwell_sensitivity", dwell_rows), ("runs", runs), ("summary", summary), ("sweep", sweep_rows),
                       ("preemption", ev_rows)):
        with open(out / f"{name}.csv", "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    result = {"summary": summary, "sweep": sweep_rows, "preemption": ev_rows,
              "dwell_sensitivity": dwell_rows, "seeds": len(seed_list)}
    (out / "results.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    return result
