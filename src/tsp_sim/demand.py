"""All random draws are made here, before any signal decision.

Scenarios run with the same seed therefore see identical vehicles, buses, dwell times,
emergency calls and radio losses (common random numbers).
"""
import numpy as np

DIRECTIONS = ("EB", "WB")


def horizon_s(base):
    s = base["simulation"]
    return s["warmup_s"] + s["measure_s"] + s["cooldown_s"]


def generate(base, period, seed):
    rng = np.random.default_rng(seed)
    T = horizon_s(base)
    n = len(base["corridor"]["signal_x_m"])
    p, tr, traffic = base["periods"][period], base["transit"], base["traffic"]
    keep = traffic["through_fraction"]
    demand = {"boundary": {}, "side_entry": {}, "cross": [], "thinning": {}, "buses": [], "ev": []}
    for d in DIRECTIONS:
        vph = p[f"{d.lower()}_vph"]
        demand["boundary"][d] = rng.poisson(vph / 3600, T)
        demand["side_entry"][d] = rng.poisson(vph * (1 - keep) / 3600, (n, T))
        cap = 2 * T
        demand["thinning"][d] = (rng.random((n, cap)) < keep, rng.normal(1.0, 0.08, (n, cap)))
    for i in range(n):
        rate = p["cross_vph"] * traffic["cross_volume_scale"][i] / 3600
        demand["cross"].append(rng.poisson(rate, (2, T)))
    last_entry = base["simulation"]["warmup_s"] + base["simulation"]["measure_s"]
    for d in DIRECTIONS:
        sched = float(rng.uniform(0, p["headway_s"]))
        while sched < last_entry:
            noise = float(np.clip(rng.normal(0, tr["entry_noise_sd_s"]), -60, 150))
            demand["buses"].append({
                "id": f"bus-{d}-{len(demand['buses'])}", "dir": d, "scheduled": sched,
                "entry": max(0.0, sched + noise),
                "dwell": np.clip(rng.normal(tr["dwell_mean_s"], tr["dwell_sd_s"], n), 0, None),
                "eta_noise": rng.normal(0, base["v2x"]["eta_noise_sd_s"], n),
                "heard": rng.random((n, 120)) < base["v2x"]["packet_delivery"],
            })
            sched += p["headway_s"]
    t = 0.0
    while True:
        t += float(rng.exponential(3600 / base["emergency"]["per_hour"]))
        if t >= last_entry:
            break
        demand["ev"].append({"id": f"ev-{len(demand['ev'])}", "entry": t,
                             "dir": DIRECTIONS[int(rng.integers(2))]})
    return demand
