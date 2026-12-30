"""Coordinated two-phase signal controller with transit priority and emergency preemption.

Phases cycle MAIN -> MAIN_CLEAR -> CROSS -> CROSS_CLEAR. Each green ends at a fixed point
of the background cycle, so priority borrows time from the next phase and the controller
is back in coordination by itself; no transition logic is needed.
"""
from dataclasses import dataclass

MAIN, MAIN_CLEAR, CROSS, CROSS_CLEAR = "main", "main_clear", "cross", "cross_clear"
BUFFER_S = 3


@dataclass
class Request:
    """Fields loosely follow a J2735 SignalRequestMessage (not an ASN.1 encoding)."""
    vehicle_id: str
    role: str            # "transit" or "emergency"
    approach: str        # "EB" or "WB"
    eta_s: float
    queue_clear_s: float  # estimated time for the queue ahead to discharge


class Controller:
    def __init__(self, offset, main_green, cross_green, clearance, main_min, cross_min,
                 preempt_min, max_ext=0, max_trunc=0, lockout_cycles=1):
        self.cycle = main_green + cross_green + 2 * clearance
        self.offset = offset
        self.main_end_local = main_green
        self.cross_end_local = main_green + clearance + cross_green
        self.clearance, self.main_min, self.cross_min = clearance, main_min, cross_min
        self.preempt_min = preempt_min
        headroom = max(0, cross_green - cross_min)
        self.max_ext = min(max_ext, headroom)
        self.max_trunc = min(max_trunc, headroom)
        self.lockout_cycles = lockout_cycles
        self.blocked_until = -1          # last background cycle that may not grant
        self.extension_for = None        # vehicle_id holding an extension
        self.counts = {"extension": 0, "truncation": 0, "preemption": 0}
        self.log = []                    # (time, vehicle_id, action)
        self._preempting = set()
        self._enter_initial()

    def _next(self, earliest, local):
        """First time >= earliest at the given point of the background cycle."""
        return earliest + (self.offset + local - earliest) % self.cycle

    def _enter(self, state, t):
        self.state, self.start = state, t
        if state == MAIN:
            self.end = self._next(t + self.main_min, self.main_end_local)
        elif state == CROSS:
            self.end = self._next(t + self.cross_min, self.cross_end_local)
            if self.end - (t + self.cross_min) > self.cycle / 2:
                # Too late to fit (only after preemption): serve the minimum, then recover.
                self.end = t + self.cross_min
        else:
            self.end = t + self.clearance
        self.scheduled_end = self.end

    def _enter_initial(self):
        local = (-self.offset) % self.cycle
        if local < self.main_end_local:
            self.state, self.end = MAIN, self.main_end_local - local
        elif local < self.main_end_local + self.clearance:
            self.state, self.end = MAIN_CLEAR, self.main_end_local + self.clearance - local
        elif local < self.cross_end_local:
            self.state, self.end = CROSS, self.cross_end_local - local
        else:
            self.state, self.end = CROSS_CLEAR, self.cycle - local
        self.start, self.scheduled_end = 0, self.end

    def step(self, t, requests):
        emergencies = [r for r in requests if r.role == "emergency"]
        if emergencies:
            self._preempt(t, emergencies)
        else:
            if self.state == MAIN and self._preempting and self.end == float("inf"):
                self._release(t)
            self._preempting.clear()

        if t >= self.end:
            following = {MAIN: MAIN_CLEAR, MAIN_CLEAR: CROSS,
                         CROSS: CROSS_CLEAR, CROSS_CLEAR: MAIN}[self.state]
            if following == CROSS and emergencies:
                following = MAIN
            if self.state == MAIN:
                self.extension_for = None
            self._enter(following, t)

        if not emergencies:
            for request in sorted(requests, key=lambda r: r.eta_s):
                if self._grant(t, request):
                    break

    def _preempt(self, t, emergencies):
        for r in emergencies:
            if r.vehicle_id not in self._preempting:
                self._preempting.add(r.vehicle_id)
                self.counts["preemption"] += 1
                self.log.append((t, r.vehicle_id, "preemption"))
        self.extension_for = None
        if self.state == MAIN:
            self.end = float("inf")
        elif self.state == CROSS:
            self.end = min(self.end, max(t, self.start + self.preempt_min))

    def _release(self, t):
        """After preemption: if the cross street is due in the background cycle, serve it now."""
        local = (t - self.offset) % self.cycle
        earliest = max(t, self.start + self.main_min)
        if self.main_end_local <= local < self.cross_end_local:
            self.end = earliest
        else:
            self.end = self._next(earliest, self.main_end_local)
        self.scheduled_end = self.end

    def _grant(self, t, r):
        cycle_index = int((t - self.offset) // self.cycle)
        if cycle_index <= self.blocked_until:
            return False
        if self.state == MAIN:
            need = max(r.eta_s, t + r.queue_clear_s) + BUFFER_S
            if not (self.max_ext and self.end < need <= self.scheduled_end + self.max_ext):
                return False
            self.end, self.extension_for, action = need, r.vehicle_id, "extension"
        elif self.state == CROSS:
            main_start = self.end + self.clearance
            if not self.max_trunc or r.eta_s - BUFFER_S >= main_start + r.queue_clear_s:
                return False
            new_end = max(self.scheduled_end - self.max_trunc, self.start + self.cross_min, t)
            if new_end >= self.end:
                return False
            self.end, action = new_end, "truncation"
        else:
            return False
        self.counts[action] += 1
        self.log.append((t, r.vehicle_id, action))
        self.blocked_until = cycle_index + self.lockout_cycles
        return True

    def check_out(self, t, vehicle_id):
        """The priority vehicle has crossed the stop bar: stop extending for it."""
        if self.state == MAIN and self.extension_for == vehicle_id:
            self.end = max(t, self.scheduled_end)
            self.extension_for = None
