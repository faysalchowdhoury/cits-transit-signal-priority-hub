"""Run the full study and redraw the figures: python run_study.py"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from tsp_sim.figures import make_all  # noqa: E402
from tsp_sim.study import run_study  # noqa: E402

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--seeds", type=int, help="replications per case (default: configs/base.yaml)")
    ap.add_argument("--workers", type=int, help="parallel processes (default: all cores)")
    args = ap.parse_args()
    result = run_study(ROOT / "results", args.seeds, args.workers)
    make_all(result, ROOT / "assets")
    print("Wrote results/ and assets/")
