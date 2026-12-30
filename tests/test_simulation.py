from dataclasses import replace

import numpy as np
import pytest

from tsp_sim.config import SCENARIOS, load_base, load_scenario
from tsp_sim.corridor import Approach, build_controllers, offsets, simulate
from tsp_sim.demand import generate
from tsp_sim.figures import pareto_front


@pytest.fixture(scope="module")
def base():
    return load_base()


def test_discharge_never_exceeds_queue_or_saturation_flow():
    a = Approach(1800)
    a.arrived = 5
    gone = [a.discharge(True) for _ in range(20)]
    assert sum(gone) == 5 and max(gone) == 1 and a.queue == 0


def test_demand_is_reproducible(base):
    a, b = generate(base, "am_peak", 3), generate(base, "am_peak", 3)
    assert np.array_equal(a["boundary"]["EB"], b["boundary"]["EB"])
    assert [v["entry"] for v in a["buses"]] == [v["entry"] for v in b["buses"]]


def test_scenarios_load(base):
    assert [load_scenario(n).name for n in SCENARIOS] == list(SCENARIOS)


def test_school_hours_limit_priority(base):
    ctrl = build_controllers(base, load_scenario("active_tsp"), "am_peak")
    assert (ctrl[3].cross_min, ctrl[3].max_trunc) == (30, 5)
    assert (ctrl[0].cross_min, ctrl[0].max_trunc) == (20, 10)


def test_passive_offsets_differ_from_traffic_offsets(base):
    assert offsets(base, load_scenario("passive_tsp"), "am_peak") != \
        offsets(base, load_scenario("no_tsp"), "am_peak")


def test_active_priority_saves_bus_delay_and_is_deterministic(base):
    none = simulate(base, load_scenario("no_tsp"), "midday", 1)
    active = simulate(base, load_scenario("active_tsp"), "midday", 1)
    assert active["extensions"] + active["truncations"] > 0
    assert active["bus_signal_delay_s"] < none["bus_signal_delay_s"]
    assert none["extensions"] == none["truncations"] == 0
    assert simulate(base, load_scenario("no_tsp"), "midday", 1) == none


def test_disabled_priority_limits_change_nothing(base):
    none = simulate(base, load_scenario("no_tsp"), "midday", 2)
    zero = simulate(base, replace(load_scenario("active_tsp"), max_extension_s=0,
                                  max_truncation_s=0), "midday", 2)
    assert zero["bus_travel_time_s"] == none["bus_travel_time_s"]
    assert zero["cross_delay_s_per_veh"] == none["cross_delay_s_per_veh"]


def test_pareto_front():
    assert pareto_front([(0, 0), (10, 5), (8, 6), (20, 9)]) == [0, 1, 3]
