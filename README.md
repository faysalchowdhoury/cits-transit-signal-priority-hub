# Connected ITS & Transit Signal Priority Hub

A Python simulator for coordinating transit signal priority (TSP), emergency preemption and
school-hour pedestrian protection on a signalized arterial. It compares **No TSP**, **Passive TSP**
and **Active TSP** (green extension and red truncation) on bus travel time, schedule adherence and
cross-street delay.

> All results are **simulated**. The corridor, volumes and timing are assumptions in
> [`configs/base.yaml`](configs/base.yaml). The model has not been calibrated against field data or
> checked against SUMO, Vissim or a controller in the loop.

## Main findings

Eight signals, 2.8 km, 20 paired replications per case.

1. **Active TSP cut bus signal delay by 19-25%** and corridor travel time by 21-36 s per trip
   (4-7%). It added 1.5-7.7 s of delay per cross-street vehicle and slightly reduced main-street delay.
2. **Offset retiming beat active TSP when dwell times were predictable.** Bus-speed offsets alone
   saved 63 s per trip with no added cross-street delay (main street: +2.2 s per vehicle). The
   advantage shrank to 38 s against 32 s for active TSP as dwell variability rose.
3. **Taking split from the cross street was the expensive part of passive TSP.** Moving 5 s of green
   saved only 15 s on its own and added 19 s per cross-street vehicle.
4. **Green extension was cheap, red truncation bought more.** At a 15 s limit, extension saved 18 s
   for +0.6 s of cross-street delay; truncation saved 39 s for +9.8 s; both together saved 62 s for +7.5 s.
5. **Faster buses ran early.** Against the No-TSP timetable, on-time performance *fell*. A TSP
   deployment needs its schedule rewritten to bank the time saved.

![Architecture: vehicle OBU, roadside unit, signal controller and TMC](assets/fig1_tsp_architecture_flow.png)

![Bus travel time and signal delay by strategy and hour](assets/fig2_transit_delay_comparison.png)

![Pareto trade-off between bus time saved and cross-street delay](assets/fig3_sidestreet_tradeoff.png)

## Scenarios

| | No TSP | Passive TSP | Active TSP |
|---|---|---|---|
| Offsets | general-traffic progression | bus progression (speed + mean dwell) | general-traffic progression |
| Main / cross green (s) | 55 / 35 | 60 / 30 | 55 / 35 |
| Priority requests | none | none | extension and truncation, up to 10 s each |
| Emergency preemption | on | on | on |

## Results by hour

| Hour | Strategy | Bus travel time (s) | Cross delay (s/veh) | Main delay (s/veh) | Person delay (h) | Early / on time / late (%) |
|---|---|---|---|---|---|---|
| AM peak | No TSP | 488 | 31.3 | 10.3 | 156 | 14 / 85 / 1 |
| | Passive | 429 | 50.1 | 11.6 | 197 | 52 / 48 / 0 |
| | Active | 467 | 34.7 | 9.7 | 157 | 25 / 75 / 0 |
| Midday | No TSP | 489 | 27.3 | 14.9 | 130 | 14 / 85 / 1 |
| | Passive | 402 | 32.5 | 14.1 | 126 | 68 / 32 / 0 |
| | Active | 453 | 28.8 | 13.7 | 124 | 30 / 70 / 0 |
| PM peak | No TSP | 485 | 34.2 | 13.1 | 192 | 14 / 83 / 2 |
| | Passive | 404 | 66.8 | 14.2 | 265 | 65 / 35 / 0 |
| | Active | 451 | 41.9 | 11.8 | 197 | 33 / 66 / 0 |

"On time" means reaching the corridor exit between 60 s early and 120 s late against a timetable
set to the mean No-TSP running time. This window is a choice made for this study, not an agency
standard. The spread of schedule deviation (48-58 s) changed little under any strategy, because
entry lateness upstream of the corridor dominates it. Confidence intervals are in
[`results/summary.csv`](results/summary.csv).

Person delay counts 35 riders per bus and 1.3 per car. Under active TSP it fell at midday and was
level or slightly higher in the peaks, so priority was not automatically a person-delay win.

### Dwell-time sensitivity (bus seconds saved per trip)

| Dwell standard deviation | Offset retiming only | Active TSP |
|---|---|---|
| 7 s | 63 | 31 |
| 15 s | 51 | 29 |
| 25 s | 38 | 32 |

Offsets are tuned to the peak direction; results are averaged over both directions.

### Conditional priority and lockout

* Granting only buses at least 30 s late saved 30 s for +3.8 s of cross delay (15 s limit). That is
  about the same exchange rate as unconditional priority with a 10 s limit, not a better one.
* Removing the one-cycle lockout at a 15 s limit saved 77 s for +11.1 s.

### Emergency preemption

| Hour | Emergency signal delay, preemption on / off (s per emergency vehicle trip) | Cross delay, on / off (s/veh) |
|---|---|---|
| AM peak | 15 / 130 | 31.3 / 29.4 |
| Midday | 29 / 179 | 27.3 / 26.1 |
| PM peak | 40 / 197 | 34.2 / 30.5 |

## How it maps to ITS controllers

| Step | Field system | In this simulator |
|---|---|---|
| Vehicle reports and asks | OBU sends J2735 BSM and SRM | a `Request` every second within 300 m (500 m for emergency), 90% delivery |
| Roadside estimates arrival | RSU holds MAP and SPaT, returns SSM | ETA with 2 s noise plus queue clearance time |
| Controller decides | NTCIP 1211 priority objects and controller firmware (for example MAXTIME) | `Controller` in [`controller.py`](src/tsp_sim/controller.py) |
| Center monitors | TMC / ATMS over NTCIP | counts of extensions, truncations and preemptions per run |

The simulator implements the **decision logic**, not the protocols. It does not encode J2735 or
speak NTCIP, and has not been tested with any vendor's controller.

Controller rules:

* Priority borrows time from the next phase inside the same background cycle, so coordination
  recovers without a transition plan.
* Cross-street minimum green is 20 s. In school hours at the two school-zone signals it is 30 s,
  which caps extension and truncation there at 5 s, and speeds drop to 20 mph.
* One priority grant per cycle, then one cycle of lockout. An extension ends when the bus clears.
* Emergency preemption overrides priority and lockout.

## Model and limitations

* One-second point-queue model: no lane changing, spillback, turn phases or pedestrian actuation.
* Two phases per signal; left turns are not modelled separately.
* Fixed-time background plan, with volumes and splits that were not optimized. A tuned baseline
  could change the size of every benefit.
* Buses share the through queue and have far-side stops at four of the eight signals.
* Radio losses are independent between messages; real losses arrive in bursts.

## Reproduce

Python 3.10 or newer.

```bash
python -m venv .venv
.venv\Scripts\activate          # Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
python -m pytest
python run_study.py             # rewrites results/ and assets/ (a few minutes)
python run_study.py --seeds 3   # quicker, noisier
```

Seeds are fixed and all random demand is drawn before any signal decision, so scenarios are
compared on identical vehicles. Figures use Times New Roman; systems without it substitute another font.

## Layout

```
configs/        corridor and the three scenarios
src/tsp_sim/    controller, demand, corridor model, study, figures
tests/          controller and simulation tests
results/        CSV and JSON output
assets/         figures (300 DPI)
```

## License

MIT. See [LICENSE](LICENSE).

## Earlier version

A previous study in this repository (4-signal median BRT corridor, J2735-style messaging, packet-loss sweep) is preserved at the [`brt-study-v1`](https://github.com/faysalchowdhoury/cits-transit-signal-priority-hub/tree/brt-study-v1) tag.
