"""The three figures: 300 dpi, white background."""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

INK, MUTED, GRID = "#1a1a1a", "#5f6368", "#e6e6e6"
BLUE, ORANGE, GREY, GREEN, PURPLE = "#0072B2", "#D55E00", "#9aa0a6", "#009E73", "#7B4FA3"
STYLE = {
    "font.family": "Times New Roman",
    "mathtext.fontset": "stix",
    "font.size": 11, "text.color": INK, "axes.labelcolor": INK, "xtick.color": INK,
    "ytick.color": INK, "axes.spines.top": False, "axes.spines.right": False,
    "figure.facecolor": "#FFFFFF", "axes.facecolor": "#FFFFFF", "savefig.facecolor": "#FFFFFF",
    "savefig.dpi": 300, "legend.frameon": False,
}


def _save(fig, path):
    fig.savefig(path, bbox_inches="tight", pad_inches=0.2)
    plt.close(fig)


def architecture(path: Path):
    fig, ax = plt.subplots(figsize=(13, 5.8))
    ax.set_xlim(0, 130)
    ax.set_ylim(0, 57)
    ax.axis("off")

    def box(x, y, w, h, title, lines, color):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=1.6",
                                    fc="#FFFFFF", ec=color, lw=1.8))
        ax.text(x + w / 2, y + h - 3.6, title, ha="center", va="center", fontsize=12.5,
                fontweight="bold", color=color)
        ax.text(x + w / 2, y + (h - 6.5) / 2, "\n".join(lines), ha="center", va="center",
                fontsize=10, color=INK, linespacing=1.6)

    def arrow(a, b, color=INK, dashed=False, rad=0.0):
        ax.add_patch(FancyArrowPatch(a, b, arrowstyle="-|>", mutation_scale=15, lw=1.5,
                                     color=color, linestyle="--" if dashed else "-",
                                     connectionstyle=f"arc3,rad={rad}"))

    def label(x, y, text, color=INK):
        ax.text(x, y, text, ha="center", va="center", fontsize=9.5, color=color, linespacing=1.4)

    ax.text(0, 54.5, "Connected transit signal priority: vehicle to traffic management center",
            fontsize=16, fontweight="bold")
    box(0, 27, 24, 23, "Vehicle OBU", ["Transit bus", "Emergency vehicle", "Position, speed, route",
                                       "Schedule lateness"], BLUE)
    box(36, 27, 24, 23, "Roadside Unit", ["Broadcasts MAP, SPaT", "Receives SRM",
                                          "Returns SSM", "Estimates arrival time"], PURPLE)
    box(72, 27, 27, 23, "Signal Controller", ["NTCIP 1211 priority objects",
                                              "e.g. MAXTIME firmware", "Green extension",
                                              "Early green (red truncation)"], ORANGE)
    box(108, 27, 22, 23, "TMC / ATMS", ["Priority logs", "Timing plans", "Performance measures",
                                        "Health alerts"], GREEN)
    arrow((24.5, 44), (35.5, 44), BLUE)
    label(30, 47, "SRM\nBSM", BLUE)
    arrow((35.5, 33), (24.5, 33), PURPLE)
    label(30, 30, "SSM\nMAP/SPaT", PURPLE)
    arrow((60.5, 44), (71.5, 44), PURPLE)
    label(66, 47, "Priority\nrequest", PURPLE)
    arrow((71.5, 33), (60.5, 33), ORANGE)
    label(66, 30, "Phase\nstate", ORANGE)
    arrow((99.5, 44), (107.5, 44), ORANGE)
    label(103.5, 47, "Events", ORANGE)
    arrow((107.5, 33), (99.5, 33), GREEN)
    label(103.5, 30, "Plans", GREEN)

    box(33, 3, 69, 16, "Request arbitration inside the controller", [
        "1. Emergency preemption    2. School-hour pedestrian minimum    3. Transit priority",
        "Guards: cross-street minimum green, max extension / truncation, lockout, check-out"],
        INK)
    arrow((85.5, 26.5), (85.5, 19.5), ORANGE, dashed=True)
    arrow((78, 19.5), (78, 26.5), INK, dashed=True)
    ax.text(0, 9, "Simulated in this repository:\nrequests, radio loss, arbitration,\n"
            "phase timing and queues.\nProtocol encoding is not implemented.",
            fontsize=9.5, color=MUTED, va="center", linespacing=1.6)
    _save(fig, path)


def _row(summary, period, scenario, metric):
    return next(r for r in summary
                if (r["period"], r["scenario"], r["metric"]) == (period, scenario, metric))


def delay_comparison(result, path: Path):
    summary = result["summary"]
    periods = ["am_peak", "midday", "pm_peak"]
    names = ["AM peak\n07-08, school zone", "Midday\n12-13", "PM peak\n17-18"]
    bars = [("no_tsp", "No TSP (baseline)", GREY), ("passive_tsp", "Passive TSP", "#8fc3e0"),
            ("active_tsp", "Active TSP", BLUE)]
    fig, axes = plt.subplots(1, 2, figsize=(13, 5.6))
    x, w = np.arange(len(periods)), 0.26
    panels = [("bus_travel_time_s", "Bus corridor travel time", "seconds per trip"),
              ("bus_signal_delay_s", "Bus signal delay", "seconds per trip")]
    for ax, (metric, title, unit) in zip(axes, panels):
        top = 0
        for k, (scenario, label, color) in enumerate(bars):
            rows = [_row(summary, p, scenario, metric) for p in periods]
            means = [r["mean"] for r in rows]
            errs = [r["ci95"] for r in rows]
            pos = x + (k - 1) * w
            ax.bar(pos, means, w * 0.94, yerr=errs, color=color, label=label,
                   error_kw={"ecolor": INK, "lw": 1, "capsize": 3})
            for px, m, e in zip(pos, means, errs):
                ax.text(px, m + e, f"{m:.0f}", ha="center", va="bottom", fontsize=9.5)
            top = max(top, max(m + e for m, e in zip(means, errs)))
        ax.set_xticks(x, names)
        ax.set_ylim(0, top * 1.12)
        ax.set_title(title, loc="left", fontweight="bold", fontsize=13)
        ax.set_ylabel(unit)
        ax.grid(axis="y", color=GRID)
        ax.set_axisbelow(True)
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", ncol=3, bbox_to_anchor=(0.5, 1.02))
    fig.text(0.5, -0.01, f"Simulated 8-signal arterial. Mean of {result['seeds']} paired "
             "replications, bars show 95% confidence intervals.", ha="center",
             fontsize=9.5, color=MUTED)
    fig.tight_layout(rect=(0, 0.01, 1, 0.93), w_pad=3)
    _save(fig, path)


def pareto_front(points):
    """Indices not dominated when maximising x and minimising y."""
    front, best = [], float("inf")
    for i in sorted(range(len(points)), key=lambda i: (-points[i][0], points[i][1])):
        if points[i][1] < best:
            front.append(i)
            best = points[i][1]
    return front[::-1]


# label positions (points) for markers that would otherwise collide
LABEL_OFFSETS = {("truncation", "5 s"): (-24, 3), ("both", "5 s"): (8, -9),
                 ("both", "10 s"): (4, 8), ("conditional", "15 s"): (6, -14)}


def tradeoff(result, path: Path):
    sweep = result["sweep"]
    families = [("extension", "Green extension only", "o", BLUE),
                ("truncation", "Red truncation only", "s", ORANGE),
                ("both", "Extension + truncation", "D", GREEN),
                ("conditional", "Late buses only (30 s+)", "^", PURPLE),
                ("no_lockout", "No lockout", "v", GREY),
                ("passive", "Passive retiming", "P", "#B8860B")]
    fig, ax = plt.subplots(figsize=(12, 6.6))
    points = [(r["bus_time_saved_s"], r["cross_delay_added_s"]) for r in sweep] + [(0.0, 0.0)]
    front = pareto_front(points)
    ax.plot([points[i][0] for i in front], [points[i][1] for i in front], color=INK, lw=1.2,
            ls="--", zorder=1, label="Pareto frontier, all options")
    priority = [(r["bus_time_saved_s"], r["cross_delay_added_s"]) for r in sweep
                if r["family"] != "passive"] + [(0.0, 0.0)]
    inner = pareto_front(priority)
    ax.plot([priority[i][0] for i in inner], [priority[i][1] for i in inner], color=MUTED, lw=1.2,
            ls=":", zorder=1, label="Frontier, signal priority only")
    for family, label, marker, color in families:
        rows = [r for r in sweep if r["family"] == family]
        ax.errorbar([r["bus_time_saved_s"] for r in rows],
                    [r["cross_delay_added_s"] for r in rows],
                    xerr=[r["saved_ci95"] for r in rows], yerr=[r["added_ci95"] for r in rows],
                    fmt=marker, ms=8, color=color, ecolor=color, elinewidth=0.8, alpha=0.95,
                    label=label, zorder=3)
    ax.plot(0, 0, "*", ms=14, color=INK, ls="none", label="No TSP", zorder=4)
    for i, r in enumerate(sweep):
        text = r["label"] if r["family"] == "passive" else f"{r['label'].split()[-2]} s"
        ax.annotate(text, points[i], textcoords="offset points",
                    xytext=LABEL_OFFSETS.get((r["family"], text), (7, -11)),
                    fontsize=9, color=MUTED)
    ax.set_xlabel("Bus corridor travel time saved (s per trip)")
    ax.set_ylabel("Added cross-street delay (s per vehicle)")
    ax.set_title("Transit time saved versus cross-street cost", loc="left", fontweight="bold",
                 fontsize=13)
    ax.grid(color=GRID)
    ax.set_axisbelow(True)
    ax.legend(loc="upper left", bbox_to_anchor=(1.01, 1), fontsize=10.5)
    fig.text(0.5, -0.01, f"Numbers give the maximum extension / truncation. Average of three hours, "
             f"{result['seeds']} paired replications, 95% intervals.", ha="center",
             fontsize=9.5, color=MUTED)
    _save(fig, path)


def make_all(result, out: Path):
    out.mkdir(parents=True, exist_ok=True)
    with plt.rc_context(STYLE):
        architecture(out / "fig1_tsp_architecture_flow.png")
        delay_comparison(result, out / "fig2_transit_delay_comparison.png")
        tradeoff(result, out / "fig3_sidestreet_tradeoff.png")
