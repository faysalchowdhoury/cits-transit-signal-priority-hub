Turning on transit signal priority is easy. Knowing who pays for it is the engineering.

I built an open-source simulator of an 8-signal arterial to compare no TSP, passive retiming and active TSP (green extension + red truncation), with emergency preemption and school-hour pedestrian minimums in the same controller logic.

What the simulation showed:

🚌 Active TSP cut bus signal delay 19–25%, for 1.5–7.7 s of added delay per cross-street vehicle.

⏱️ Retiming offsets to bus speed did even better when dwell times were predictable (63 s saved per trip vs 31 s). With highly variable dwell, the gap nearly closed (38 s vs 32 s). Check your dwell data before choosing.

⚖️ Shifting 5 s of split to the main street was a poor trade: 15 s saved on its own, 19 s more delay per cross-street vehicle.

📋 Faster buses started running early. If the schedule isn't rewritten, on-time performance can get worse after TSP goes live.

This is a simulation with assumed volumes, not field-calibrated results. The next step for any real corridor is high-resolution controller data, AVL dwell records and a hardware-in-the-loop check.

SigOps and ITS folks: do you grant priority to every bus, or only late ones?

Code, figures and tests: https://github.com/faysalchowdhoury/cits-transit-signal-priority-hub

#TransitSignalPriority #TrafficEngineering #ITS #SignalOperations #ConnectedVehicles
