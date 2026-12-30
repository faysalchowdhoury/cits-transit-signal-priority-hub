"""Load the corridor file and the TSP scenario files."""
from dataclasses import dataclass
from pathlib import Path

import yaml

CONFIG_DIR = Path(__file__).resolve().parents[2] / "configs"
SCENARIOS = ("no_tsp", "passive_tsp", "active_tsp")


@dataclass(frozen=True)
class Scenario:
    name: str
    label: str
    progression: str
    main_green_shift_s: int
    active: bool
    preemption: bool
    max_extension_s: int = 0
    max_truncation_s: int = 0
    lockout_cycles: int = 1
    lateness_threshold_s: float | None = None


def load_base(path: Path | None = None) -> dict:
    return yaml.safe_load((path or CONFIG_DIR / "base.yaml").read_text(encoding="utf-8"))


def load_scenario(name: str) -> Scenario:
    return Scenario(**yaml.safe_load((CONFIG_DIR / f"{name}.yaml").read_text(encoding="utf-8")))
