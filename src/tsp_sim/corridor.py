"""One-second point-queue simulation of the two-way arterial.

Every approach is a first-in-first-out vertical queue. A bus or emergency vehicle takes a
place in the main-street queue and crosses the stop bar when the vehicles ahead have gone.
"""
import math

import numpy as np

from .controller import CROSS, CROSS_CLEAR, MAIN, MAIN_CLEAR, Controller, Request
from .demand import DIRECTIONS, generate, horizon_s


class Approach:
    def __init__(self, sat_vph):
        self.rate = sat_vph / 3600
        self.arrived = self.departed = 0
        self.credit = 0.0

    @property
    def queue(self):
        return self.arrived - self.departed

    def discharge(self, serving):
        if not serving:
            self.credit = 0.0
            return 0
        self.credit += self.rate
        n = min(int(self.credit), self.queue)
        self.departed += n
        self.credit -= n
        if not self.queue:
            self.credit = min(self.credit, 1.0)
        return n


def path(direction, n):
    return list(range(n)) if direction == "EB" else list(range(n - 1, -1, -1))


def link_speed(base, a, b, nominal, school_active):
    c = base["corridor"]
    if school_active and (a in c["school_signals"] or b in c["school_signals"]):
        return min(nominal, c["school_speed_mps"])
    return nominal


def offsets(base, scenario, period):
    """One-way progression in the peak direction."""
    c, p = base["corridor"], base["periods"][period]
    x = c["signal_x_m"]
    order = path(p["peak_direction"], len(x))
    bus = scenario.progression == "bus"
    out, t = [0] * len(x), 0.0
    for a, b in zip(order, order[1:]):
        nominal = c["bus_speed_mps" if bus else "car_speed_mps"]
        t += abs(x[b] - x[a]) / link_speed(base, a, b, nominal, p["school_active"])
        if bus and a in c["stops_after"]:
            t += base["transit"]["dwell_mean_s"]
        out[b] = round(t) % base["signal"]["cycle_s"]
    return out


def build_controllers(base, scenario, period):
    c, s = base["corridor"], base["signal"]
    school = base["periods"][period]["school_active"]
    shift = scenario.main_green_shift_s
    out = []
    for i, off in enumerate(offsets(base, scenario, period)):
        protected = school and i in c["school_signals"]
        cross_min = s["school_cross_min_green_s" if protected else "cross_min_green_s"]
        cross_green = max(s["cross_green_s"] - shift, cross_min)
        main_green = s["main_green_s"] + s["cross_green_s"] - cross_green
        out.append(Controller(off, main_green, cross_green, s["clearance_s"], s["main_min_green_s"],
                              cross_min, s["preempt_min_green_s"], scenario.max_extension_s,
                              scenario.max_truncation_s, scenario.lockout_cycles))
    return out


def planned_times(base, period, direction):
    """Timetable: seconds from corridor entry to each stop bar."""
    c = base["corridor"]
    x, school = c["signal_x_m"], base["periods"][period]["school_active"]
    order = path(direction, len(x))
    t, out = c["approach_m"] / c["bus_speed_mps"], {}
    for k, i in enumerate(order):
        out[i] = t
        if k + 1 < len(order):
            j = order[k + 1]
            t += abs(x[j] - x[i]) / link_speed(base, i, j, c["bus_speed_mps"], school) + 10
            t += base["transit"]["dwell_mean_s"] if i in c["stops_after"] else 0
    return out


def simulate(base, scenario, period, seed):
    c, tr, v2x = base["corridor"], base["transit"], base["v2x"]
    traffic, sim = base["traffic"], base["simulation"]
    p = base["periods"][period]
    x, n, T = c["signal_x_m"], len(c["signal_x_m"]), horizon_s(base)
    t0, t1 = sim["warmup_s"], sim["warmup_s"] + sim["measure_s"]
    school = p["school_active"]
    demand = generate(base, period, seed)
    ctrl = build_controllers(base, scenario, period)

    main = {d: [Approach(traffic["main_sat_vph"]) for _ in range(n)] for d in DIRECTIONS}
    cross = [[Approach(traffic["cross_sat_vph"]) for _ in range(2)] for _ in range(n)]
    platoon = {d: np.zeros((n, T), dtype=int) for d in DIRECTIONS}
    through_count = {d: [0] * n for d in DIRECTIONS}
    priority_places = {d: [set() for _ in range(n)] for d in DIRECTIONS}
    totals = {"main": [0, 0], "cross": [0, 0]}  # [vehicle-seconds, arrivals] in the window

    plans = {d: planned_times(base, period, d) for d in DIRECTIONS}
    vehicles = []
    for role, group in (("transit", demand["buses"]), ("emergency", demand["ev"])):
        for g in group:
            speed = c["bus_speed_mps"] if role == "transit" else base["emergency"]["speed_mps"]
            first = path(g["dir"], n)[0]
            vehicles.append({**g, "role": role, "k": 0, "place": None, "delay": 0.0, "stops": 0,
                             "arrive": math.ceil(g["entry"] + c["approach_m"] / speed),
                             "ready": g["entry"], "speed": speed, "first": first, "exit": None})

    for t in range(T):
        counting = t0 <= t < t1
        # 1. arrivals
        for d in DIRECTIONS:
            order = path(d, n)
            for k, i in enumerate(order):
                new = demand["boundary"][d][t] if k == 0 else \
                    platoon[d][i, t] + demand["side_entry"][d][i, t]
                main[d][i].arrived += int(new)
                totals["main"][1] += int(new) if counting else 0
        for i in range(n):
            for side in range(2):
                new = int(demand["cross"][i][side, t])
                cross[i][side].arrived += new
                totals["cross"][1] += new if counting else 0

        # 2. priority vehicles join queues and send requests
        requests = [[] for _ in range(n)]
        for v in vehicles:
            if v["exit"] is not None or t < v["ready"]:
                continue
            d = v["dir"]
            i = path(d, n)[v["k"]]
            approach = main[d][i]
            if v["place"] is None and t >= v["arrive"]:
                approach.arrived += 1
                v["place"] = approach.arrived
                priority_places[d][i].add(v["place"])
            emergency = v["role"] == "emergency"
            reach = v2x["emergency_range_m" if emergency else "range_m"] / v["speed"]
            if t < v["arrive"] - reach:
                continue
            if emergency:
                if not scenario.preemption:
                    continue
            else:
                if not scenario.active:
                    continue
                age = min(int(t - (v["arrive"] - reach)), 119)
                if not v["heard"][i, age]:
                    continue
                if scenario.lateness_threshold_s is not None:
                    late = v["arrive"] - (v["scheduled"] + plans[d][i])
                    if late < scenario.lateness_threshold_s:
                        continue
            ahead = (v["place"] - 1 if v["place"] else approach.arrived) - approach.departed
            eta = max(t, v["arrive"] + (0 if emergency else v["eta_noise"][i]))
            requests[i].append(Request(v["id"], v["role"], d, eta, max(0, ahead) / approach.rate))

        # 3. signals
        for i in range(n):
            ctrl[i].step(t, requests[i])

        # 4. discharge
        for i in range(n):
            s = ctrl[i]
            elapsed = t - s.start
            clearing = elapsed < traffic["yellow_used_s"]
            main_serving = (s.state == MAIN and elapsed >= traffic["startup_lost_s"]) or \
                           (s.state == MAIN_CLEAR and clearing)
            cross_serving = (s.state == CROSS and elapsed >= traffic["startup_lost_s"]) or \
                            (s.state == CROSS_CLEAR and clearing)
            for d in DIRECTIONS:
                approach = main[d][i]
                before = approach.departed
                gone = approach.discharge(main_serving)
                order = path(d, n)
                k = order.index(i)
                if k + 1 == n:
                    continue
                j = order[k + 1]
                tt = abs(x[j] - x[i]) / link_speed(base, i, j, c["car_speed_mps"], school)
                keep, jitter = demand["thinning"][d]
                for place in range(before + 1, before + gone + 1):
                    if place in priority_places[d][i]:
                        continue
                    m = through_count[d][i]
                    through_count[d][i] += 1
                    when = t + max(1, round(tt * jitter[i, m]))
                    if keep[i, m] and when < T:
                        platoon[d][j, when] += 1
            for approach in cross[i]:
                approach.discharge(cross_serving)

        # 5. priority vehicles that reached the front leave
        for v in vehicles:
            if v["exit"] is not None or v["place"] is None:
                continue
            d = v["dir"]
            order = path(d, n)
            i = order[v["k"]]
            if main[d][i].departed < v["place"]:
                continue
            wait = t - v["arrive"]
            if wait >= 2:
                wait += tr["stop_penalty_s"]
                v["stops"] += 1
            v["delay"] += wait
            ctrl[i].check_out(t, v["id"])
            leave = v["arrive"] + wait
            v["place"] = None
            if v["k"] + 1 == n:
                v["exit"] = leave
                continue
            j = order[v["k"] + 1]
            dwell = 0.0
            if v["role"] == "transit" and i in c["stops_after"]:
                dwell = float(v["dwell"][i])
            speed = link_speed(base, i, j, v["speed"], school)
            v["k"] += 1
            v["ready"] = leave + dwell
            v["arrive"] = math.ceil(leave + dwell + abs(x[j] - x[i]) / speed)

        # 6. queue delay
        if counting:
            totals["main"][0] += sum(a.queue for d in DIRECTIONS for a in main[d])
            totals["cross"][0] += sum(a.queue for pair in cross for a in pair)

    return summarise(base, scenario, period, vehicles, totals, ctrl)


def summarise(base, scenario, period, vehicles, totals, ctrl):
    sim, tr = base["simulation"], base["transit"]
    t0, t1 = sim["warmup_s"], sim["warmup_s"] + sim["measure_s"]
    done = [v for v in vehicles if t0 <= v["entry"] < t1]
    if any(v["exit"] is None for v in done):
        raise RuntimeError("a priority vehicle did not clear the corridor; lengthen cooldown_s")
    buses = [v for v in done if v["role"] == "transit"]
    evs = [v for v in done if v["role"] == "emergency"]
    mean = lambda values: float(np.mean(values)) if values else float("nan")
    main_delay = totals["main"][0] / totals["main"][1]
    cross_delay = totals["cross"][0] / totals["cross"][1]
    bus_delay = mean([v["delay"] for v in buses])
    person_s = (tr["car_occupancy"] * (totals["main"][0] + totals["cross"][0])
                + tr["occupancy"] * sum(v["delay"] for v in buses))
    return {
        "scenario": scenario.name,
        "period": period,
        "bus_travel_time_s": mean([v["exit"] - v["entry"] for v in buses]),
        "bus_signal_delay_s": bus_delay,
        "bus_stops": mean([v["stops"] for v in buses]),
        "cross_delay_s_per_veh": cross_delay,
        "main_delay_s_per_veh": main_delay,
        "person_delay_h": person_s / 3600,
        "ev_signal_delay_s": mean([v["delay"] for v in evs]),
        "extensions": sum(s.counts["extension"] for s in ctrl),
        "truncations": sum(s.counts["truncation"] for s in ctrl),
        "preemptions": sum(s.counts["preemption"] for s in ctrl),
        # exit time relative to scheduled entry, per bus; used for schedule adherence
        "bus_running": [(v["dir"], v["exit"] - v["scheduled"]) for v in buses],
    }
