"""Turn the CSVs in bench/results/ into the charts for the report (docs/charts/*.png).

Owner: Selim Ramzy

Run the benchmarks first, then:
    python -m bench.make_charts
"""
import csv
import os

import matplotlib
matplotlib.use("Agg")                      # draw to files, no window
import matplotlib.pyplot as plt

from bench.common import RESULTS_DIR

OUT = os.path.join(os.path.dirname(__file__), "..", "docs", "charts")

# Colors: one blue + one orange (colorblind-safe pair), grey text and grid
JSON_COLOR, BIN_COLOR = "#257de0", "#f47230"
INK, INK2, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"

plt.rcParams.update({
    "font.size": 10, "text.color": INK, "axes.labelcolor": INK2,
    "xtick.color": INK2, "ytick.color": INK2, "axes.edgecolor": AXIS,
    "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "axes.grid.axis": "y", "grid.color": GRID, "grid.linewidth": 0.8,
    "axes.axisbelow": True, "legend.frameon": False,
})


def read(name):
    with open(os.path.join(RESULTS_DIR, name)) as f:
        return list(csv.DictReader(f))


def legend_on_top(ax):
    """Legend in the title row (right side), so it never covers data."""
    ax.legend(loc="lower right", bbox_to_anchor=(1, 1.0), ncols=2, fontsize=9,
              borderaxespad=0.2, handlelength=1.4)


def save(fig, name):
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, name)
    fig.tight_layout()
    fig.savefig(path, dpi=200)
    plt.close(fig)
    print(f"saved {os.path.normpath(path)}")


def paired_bars(ax, labels, a_vals, b_vals, fmt):
    """JSON and binary bars side by side, each with its value written on top."""
    xs = range(len(labels))
    w = 0.36
    for offset, vals, color, name in ((-w / 2 - 0.01, a_vals, JSON_COLOR, "P1: JSON"),
                                      (w / 2 + 0.01, b_vals, BIN_COLOR, "P2: Binary")):
        bars = ax.bar([x + offset for x in xs], vals, w, color=color, label=name)
        for bar, v in zip(bars, vals):
            ax.annotate(fmt(v), (bar.get_x() + bar.get_width() / 2, bar.get_height()),
                        xytext=(0, 2), textcoords="offset points", ha="center", va="bottom",
                        fontsize=8, color=INK)
    ax.set_xticks(list(xs), labels)
    ax.margins(y=0.15)


def chart_sizes():
    rows = read("protocol_sizes.csv")
    single = [r for r in rows if not r["message"].startswith("sync_resp")]
    batch = [r for r in rows if r["message"].startswith("sync_resp")]
    fig, (ax, ax2) = plt.subplots(1, 2, figsize=(7, 3.2), width_ratios=[4, 1.3])
    paired_bars(ax, [r["message"].replace(" (", "\n(") for r in single],
                [int(r["json_bytes"]) for r in single], [int(r["binary_bytes"]) for r in single],
                lambda v: f"{v}")
    ax.set_ylabel("Bytes on the wire")
    ax.set_ylim(bottom=0)
    ax.set_title("Message size: binary is 33–64% smaller", loc="left", fontsize=11)
    paired_bars(ax2, [r["message"].replace(" (", "\n(") for r in batch],
                [int(r["json_bytes"]) for r in batch], [int(r["binary_bytes"]) for r in batch],
                lambda v: f"{v}")
    ax2.set_ylim(bottom=0)
    ax.set_ylim(top=max(int(r["json_bytes"]) for r in single) * 1.35)   # room for the legend
    ax.legend(loc="upper left", ncols=2, fontsize=9)
    save(fig, "protocol_sizes.png")


def chart_latency():
    rows = {(r["protocol"], r["measure"]): r for r in read("latency.csv")}
    labels = ["Ack: mean", "Ack: p95", "Delivery: mean", "Delivery: p95"]
    keys = [("ack", "mean_ms"), ("ack", "p95_ms"), ("delivery", "mean_ms"), ("delivery", "p95_ms")]
    j = [float(rows[("json", m)][k]) for m, k in keys]
    b = [float(rows[("bin", m)][k]) for m, k in keys]
    fig, ax = plt.subplots(figsize=(7, 3.2))
    paired_bars(ax, labels, j, b, lambda v: f"{v:.2f}")
    ax.set_ylabel("Milliseconds")
    ax.set_title("Latency per message, one at a time", loc="left", fontsize=11)
    legend_on_top(ax)
    save(fig, "latency.png")


def chart_scaling():
    rows = read("scaling.csv")
    xs = [int(r["clients"]) for r in rows]
    fig, ax = plt.subplots(figsize=(7, 3.2))
    for key, color, name in (("mean_ms", JSON_COLOR, "Mean"), ("p95_ms", BIN_COLOR, "p95")):
        ys = [float(r[key]) for r in rows]
        ax.plot(xs, ys, color=color, linewidth=2, marker="o", markersize=5, label=name)
        ax.annotate(f"{ys[-1]:.1f} ms", (xs[-1], ys[-1]), xytext=(6, 0),
                    textcoords="offset points", va="center", fontsize=8, color=INK)
    ax.set_xticks(xs)
    rate = float(rows[0]["offered_msgs_per_s"]) / int(rows[0]["clients"])
    ax.set_xlabel(f"Clients connected at once (each sending {rate:g} msg/s, JSON/binary mix)")
    ax.set_ylabel("Delivery latency (ms)")
    lost = sum(int(r["lost"]) for r in rows)
    dup = sum(int(r["duplicates"]) for r in rows)
    sent = sum(int(r["messages_sent"]) for r in rows)
    ax.set_title(f"Scaling: {sent:,} msgs, {lost} lost, {dup} duplicated", loc="left", fontsize=11)
    ax.set_ylim(bottom=0)
    ax.margins(x=0.12)
    legend_on_top(ax)
    save(fig, "scaling.png")


def chart_groups():
    rows = read("groups.csv")
    xs = [int(r["group_size"]) for r in rows]
    fig, ax = plt.subplots(figsize=(7, 3.2))
    for key, color, name in (("first_mean_ms", JSON_COLOR, "First member receives (mean)"),
                             ("last_mean_ms", BIN_COLOR, "All members received (mean)")):
        ys = [float(r[key]) for r in rows]
        ax.plot(xs, ys, color=color, linewidth=2, marker="o", markersize=5, label=name)
        ax.annotate(f"{ys[-1]:.2f} ms", (xs[-1], ys[-1]), xytext=(6, 0),
                    textcoords="offset points", va="center", fontsize=8, color=INK)
    ax.set_xticks(xs, [("2\n(direct)" if x == 2 else str(x)) for x in xs])
    ax.set_xlabel("Members in the chat")
    ax.set_ylabel("Delivery latency (ms)")
    ax.set_title("Group chat: cost of sending to more members", loc="left", fontsize=11)
    ax.set_ylim(bottom=0)
    ax.margins(x=0.12)
    ax.legend(loc="lower left", ncols=2, fontsize=9)
    save(fig, "groups.png")


if __name__ == "__main__":
    chart_sizes()
    chart_latency()
    chart_scaling()
    chart_groups()      
