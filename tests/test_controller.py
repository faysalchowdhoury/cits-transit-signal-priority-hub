from tsp_sim.controller import CROSS, MAIN, Controller, Request


def make(**kw):
    args = dict(offset=0, main_green=55, cross_green=35, clearance=5, main_min=15,
                cross_min=20, preempt_min=10, max_ext=10, max_trunc=10)
    args.update(kw)
    return Controller(**args)


def run(ctrl, seconds, requests=lambda t: []):
    states = []
    for t in range(seconds):
        ctrl.step(t, requests(t))
        states.append(ctrl.state)
    return states


def green_starts(states, phase):
    return [t for t in range(1, len(states)) if states[t] == phase and states[t - 1] != phase]


def bus(t_from, t_to, eta):
    return lambda t: [Request("b", "transit", "EB", eta, 0)] if t_from <= t <= t_to else []


def ambulance(t_from, t_to):
    return lambda t: [Request("a", "emergency", "EB", t_to, 0)] if t_from <= t <= t_to else []


def test_background_cycle():
    states = run(make(), 300)
    assert green_starts(states, CROSS) == [60, 160, 260]
    assert green_starts(states, MAIN) == [100, 200]


def test_green_extension_borrows_from_cross_street_and_keeps_coordination():
    states = run(make(), 300, bus(40, 58, 58))
    assert green_starts(states, CROSS)[0] == 66
    assert green_starts(states, MAIN) == [100, 200]


def test_red_truncation_starts_main_green_early():
    states = run(make(), 300, bus(65, 80, 80))
    assert green_starts(states, MAIN) == [90, 200]
    assert green_starts(states, CROSS)[1] == 160


def test_truncation_respects_cross_street_minimum():
    states = run(make(cross_min=30, max_trunc=30), 200, bus(65, 80, 80))
    assert green_starts(states, MAIN)[0] == 95


def test_lockout_blocks_the_next_cycle():
    ctrl = make()
    run(ctrl, 300, lambda t: bus(65, 80, 80)(t) + bus(165, 180, 180)(t))
    assert ctrl.counts["truncation"] == 1


def test_check_out_ends_extension():
    ctrl = make()
    for t in range(62):
        ctrl.step(t, bus(40, 56, 60)(t))
        if t == 57:
            ctrl.check_out(t, "b")
    assert ctrl.state != MAIN and ctrl.end <= 63


def test_preemption_holds_main_then_serves_the_overdue_cross_street():
    states = run(make(), 300, ambulance(40, 70))
    assert all(s == MAIN for s in states[:71])
    assert green_starts(states, CROSS)[0] == 76
    assert green_starts(states, MAIN)[:2] == [101, 200]    # one second late, then recovered


def test_preemption_cuts_cross_street_green():
    states = run(make(), 200, ambulance(62, 90))
    assert green_starts(states, MAIN)[0] == 75
