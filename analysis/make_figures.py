#!/usr/bin/env python3
"""
Figures for the agent vs. human comparison, from analysis/output/results.json only.

Style and colours follow software-id-resolution/analysis/make_paper_figures.py: Same blue, Different
orange, Unclear aqua. Agent and annotators are therefore told apart by shade and marker, not by those hues.
Titles are left to the captions.

    uv run --group analysis python analysis/make_figures.py
"""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.ticker import PercentFormatter

HERE = Path(__file__).resolve().parent
BLUE, ORANGE, NAVY = "#2a78d6", "#eb6834", "#104281"
INK, INK_2, MUTED, GRID, BASELINE = "#0b0b0b", "#52514e", "#898781", "#e1e0d9", "#c3c2b7"
SEQ = LinearSegmentedColormap.from_list("blue_seq", ["#ffffff", "#cde2fb", "#6da7ec", "#2a78d6", "#184f95"])
ONE_COL, TWO_COL = 3.5, 7.2
WHO = [("agent", "Agent", NAVY, "o"), ("annotators", "Annotators", MUTED, "s")]
LABELS, VERDICTS = ["Same", "Different", "Unclear"], ["Same", "Different", "Unclear", "No verdict"]


def style():
    plt.rcParams.update({
        "font.family": "sans-serif", "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"],
        "font.size": 7.5, "axes.edgecolor": BASELINE, "axes.linewidth": 0.6, "axes.labelcolor": INK_2,
        "axes.spines.top": False, "axes.spines.right": False, "axes.spines.left": False,
        "xtick.color": INK_2, "ytick.color": INK, "ytick.major.size": 0, "xtick.major.size": 0,
        "text.color": INK, "pdf.fonttype": 42, "svg.fonttype": "none", "svg.hashsalt": "curation-agent",
        "legend.frameon": False, "figure.facecolor": "white", "savefig.facecolor": "white"})


def save(fig, out, name):
    fig.savefig(out / f"{name}.pdf", bbox_inches="tight", metadata={"CreationDate": None})
    fig.savefig(out / f"{name}.svg", bbox_inches="tight", metadata={"Date": None})
    fig.savefig(out / f"{name}.png", bbox_inches="tight", dpi=300)
    plt.close(fig)


def dot(ax, y, value, ci, color, marker="o", label=True):
    """A point with its 95% interval and the value printed to the right of the interval."""
    ax.plot(ci, [y, y], color=color, lw=1.5, solid_capstyle="round", zorder=2, clip_on=False)
    ax.plot(value, y, marker, color=color, ms=6, mec="white", mew=1, zorder=3, clip_on=False)
    if label:
        ax.text(max(ci[1], value) + 0.025, y, f"{100 * value:.0f}%", va="center", fontsize=7)


def percent_axis(ax, rows, label, lo=0):
    ax.set_xlim(lo, 1.0)
    ax.set_ylim(-rows + 0.5, 0.5)
    ax.xaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    ax.grid(axis="x", color=GRID, lw=0.6)
    ax.set_axisbelow(True)
    ax.set_xlabel(label)


def who_legend(fig, x, names=None):
    h = [plt.Line2D([], [], color=c, marker=m, ms=5, lw=1.5, mec="white") for _, _, c, m in WHO]
    fig.legend(h, names or [t for _, t, _, _ in WHO], loc="lower center", bbox_to_anchor=(x, 0.92), ncol=2,
               fontsize=7, columnspacing=1.2, handletextpad=0.4)


def fig_round3(r, out):
    x = r["round3"]["criteria"]
    fig, (a, b) = plt.subplots(1, 2, figsize=(TWO_COL, 2.2), gridspec_kw={"wspace": 0.55})
    rows = [("three_label", "All three labels"), ("unclear_out", "Same / Different\nonly")]
    for i, (t, _) in enumerate(rows):
        for (key, _, color, marker), dy in zip(WHO, (0.15, -0.15)):
            dot(a, -i + dy, x[t][key]["value"], x[t][key]["ci95"], color, marker)
    a.set_yticks([0, -1], [f"{text}\n(n = {x[t]['n_pairs']})" for t, text in rows])
    percent_axis(a, 2, "Match with an annotator")
    rows = [("all", "Any agreed label"), ("same", "Agreed Same"), ("different", "Agreed Different")]
    for i, (t, _) in enumerate(rows):
        y = x["yardstick"][t]
        for (key, _, color, marker), dy in zip(WHO, (0.15, -0.15)):
            m = y["agent_match" if key == "agent" else "annotator_match"]
            dot(b, -i + dy, m["value"], m["ci95"], color, marker)
    b.set_yticks([0, -1, -2], [f"{text}\n(n = {x['yardstick'][t]['n_comparisons']})" for t, text in rows])
    percent_axis(b, 3, "Match with two annotators who agree")
    for ax, tag in ((a, "A"), (b, "B")):
        ax.text(-0.36, 1.03, tag, transform=ax.transAxes, fontweight="bold", fontsize=9)
    who_legend(fig, 0.5)
    save(fig, out, "fig1_round3_agreement")


def fig_confusion(r, out):
    c, u = r["accuracy"]["criteria"]["confusion"], r["unresolved_pairs"]["criteria"]
    rows = [(l, [c[l][v] for v in VERDICTS]) for l in LABELS] + [("Unresolved", [u[v]["k"] for v in VERDICTS])]
    fig, ax = plt.subplots(figsize=(ONE_COL, 2.3))
    for i, (_, k) in enumerate(rows):
        y = -i - (0.2 if i == 3 else 0)
        for j, n in enumerate(k):
            s = n / sum(k)
            ax.add_patch(plt.Rectangle((j + 0.015, y - 0.485), 0.97, 0.97, color=SEQ(s), lw=0))
            ax.text(j + 0.5, y, f"{n}\n{'<1' if 0 < s < 0.005 else format(100 * s, '.0f')}%", ha="center", va="center", fontsize=7,
                    color="white" if s > 0.6 else INK, linespacing=1.2)
    ax.set_yticks([0, -1, -2, -3.2], [f"{t}\n(n = {sum(k)})" for t, k in rows])
    ax.set_xticks([j + 0.5 for j in range(4)], VERDICTS)
    ax.xaxis.tick_top()
    ax.xaxis.set_label_position("top")
    ax.set_xlabel("Agent verdict")
    ax.set_ylabel("Human final label")
    ax.set_xlim(0, 4)
    ax.set_ylim(-3.7, 0.5)
    for s in ax.spines.values():
        s.set_visible(False)
    save(fig, out, "fig2_confusion")


def fig_errors(r, out):
    rows = [("criteria", "Agent,\nwith guide"), ("original", "Agent,\nwithout guide"),
            ("shared_url", "Baseline:\nshared URL"), ("always_same", "Baseline:\nalways Same")]
    fig, axes = plt.subplots(1, 2, figsize=(TWO_COL, 1.9), sharey=True, gridspec_kw={"wspace": 0.12})
    d = r["data"]["final_labels"]
    for ax, key, color, label in (
            (axes[0], "false_same", BLUE, f"Different pairs called Same (n = {d['Different']})"),
            (axes[1], "false_different", ORANGE, f"Same pairs called Different (n = {d['Same']})")):
        for i, (run, _) in enumerate(rows):
            e = r["accuracy"][run]["decisive"][key]
            ax.barh(-i, e["value"], 0.45, color=color)
            ax.plot(e["ci95"], [-i, -i], color=INK, lw=1)
            ax.text(e["ci95"][1] + 0.02, -i, f"{100 * e['value']:.1f}%", va="center", fontsize=7)
        percent_axis(ax, len(rows), label)
        ax.set_xlim(0, 1.12)
        ax.set_xticks([0, 0.25, 0.5, 0.75, 1])
    axes[0].set_yticks([-i for i in range(len(rows))], [t for _, t in rows])
    save(fig, out, "fig3_errors")


GROUPS = [("confidence", "Agent confidence", ["High", "Medium", "Low"]),
          ("pages", "Pages opened by the agent", ["All pages read", "At least one failed", "No page opened"]),
          ("missing_link", "Links in the records", ["Both have a link", "Link missing"]),
          ("flagged", "Automated screening", ["Not flagged", "Possible fork or rewrite"]),
          ("resolution", "Human label settled by", ["round1_confident", "round2_consensus", "round3_majority"])]
TEXT = {"round1_confident": "One confident annotator", "round2_consensus": "Two who agreed",
        "round3_majority": "Majority of three"}


def fig_subgroups(r, out):
    fig, ax = plt.subplots(figsize=(4.6, 3.9))
    y, ticks, names = 0, [], []
    for key, title, values in GROUPS:
        ax.text(-0.02, y, title, transform=ax.get_yaxis_transform(), ha="right", va="center",
                fontweight="bold", fontsize=7.5)
        for v in values:
            c = r["subgroups"][key].get(v, {}).get("correct")
            if not c or not c["n"]:
                continue
            y -= 1
            dot(ax, y, c["share"], c["ci95"], NAVY)
            ticks.append(y)
            names.append(f"{TEXT.get(v, v)} (n = {c['n']})")
        y -= 1.4
    ax.set_yticks(ticks, names)
    percent_axis(ax, 1, "Agent verdict equals the final label")
    ax.set_ylim(y + 0.8, 0.6)
    save(fig, out, "fig4_subgroups")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--output", type=Path, default=HERE / "output")
    args = parser.parse_args()
    r = json.loads((args.output / "results.json").read_text())
    out = args.output / "figures"
    out.mkdir(parents=True, exist_ok=True)
    style()
    for f in (fig_round3, fig_confusion, fig_errors, fig_subgroups):
        f(r, out)
    print(f"4 figures (pdf, svg, png) -> {out}")


if __name__ == "__main__":
    main()
