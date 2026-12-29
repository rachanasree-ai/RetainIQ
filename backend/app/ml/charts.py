"""Static charts for the exploratory analysis."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # draw to files; no window needed

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from matplotlib.axes import Axes
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.figure import Figure
from matplotlib.ticker import PercentFormatter

from app.ml import schema

BLUE, ORANGE = "#257de0", "#f47230"
INK, MUTED, GRID = "#191919", "#666666", "#e6e6e6"
BLUES = LinearSegmentedColormap.from_list("blues", ["#cce3fd", "#338ced", "#0e3d7e"])

STYLE = {
    "font.family": "sans-serif",
    "font.size": 10,
    "text.color": INK,
    "axes.labelcolor": MUTED,
    "axes.edgecolor": GRID,
    "axes.titlesize": 11,
    "axes.titleweight": "bold",
    "axes.titlelocation": "left",
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.axisbelow": True,
    "grid.color": GRID,
    "grid.linewidth": 0.8,
    "xtick.color": MUTED,
    "ytick.color": MUTED,
    "figure.constrained_layout.use": True,
}


def churn_by_feature(tables: dict[str, pd.DataFrame], overall: float, path: Path) -> None:
    """One panel per feature, all sharing the same scale so bars compare across panels."""
    with plt.rc_context(STYLE):
        figure, axes = plt.subplots(2, 2, figsize=(11, 5.6), sharex=True)
        for axis, (title, table) in zip(axes.flat, tables.items(), strict=True):
            ordered = table.sort_values("churn_rate")
            axis.barh(ordered.index.astype(str), ordered["churn_rate"], height=0.5, color=BLUE)
            for position, rate in enumerate(ordered["churn_rate"]):
                axis.text(rate + 0.008, position, f"{rate:.0%}", va="center", color=INK)
            axis.axvline(overall, color=MUTED, linewidth=1.5, linestyle=(0, (4, 3)), zorder=3)
            axis.set_title(title)
            axis.xaxis.set_major_formatter(PercentFormatter(1, decimals=0))
            axis.grid(axis="x")
            axis.tick_params(length=0)
        axes.flat[0].set_xlim(0, 0.55)
        figure.suptitle(
            f"Churn rate by feature (dashed line: all training customers, {overall:.1%})",
            x=0.01,
            ha="left",
            fontweight="bold",
        )
        save_figure(figure, path)


def churn_by_tenure(table: pd.DataFrame, path: Path) -> None:
    with plt.rc_context(STYLE):
        figure, axis = plt.subplots(figsize=(7.5, 4.2))
        rates = table["churn_rate"]
        errors = np.vstack([rates - table["ci_low"], table["ci_high"] - rates])
        axis.bar(table.index.astype(str), rates, width=0.4, color=BLUE)
        axis.errorbar(range(len(table)), rates, yerr=errors, fmt="none", ecolor=INK, elinewidth=1.2)
        for position, (rate, high) in enumerate(zip(rates, table["ci_high"], strict=True)):
            axis.text(position, high + 0.01, f"{rate:.0%}", ha="center", color=INK)
        axis.set_title("Churn rate by months with the company (lines: 95% interval)")
        axis.set_xlabel("Tenure in months")
        axis.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
        axis.set_ylim(0, float(table["ci_high"].max()) + 0.08)
        axis.grid(axis="y")
        axis.tick_params(length=0)
        save_figure(figure, path)


def monthly_charge_distribution(frame: pd.DataFrame, path: Path) -> None:
    groups = [("Stayed", 0, BLUE), ("Churned", 1, ORANGE)]
    with plt.rc_context(STYLE):
        figure, axis = plt.subplots(figsize=(7.5, 4.2))
        for label, outcome, color in groups:
            charges = frame.loc[frame[schema.TARGET] == outcome, "monthly_charges"]
            sns.histplot(
                x=charges,
                bins=np.arange(15, 126, 5),
                stat="percent",
                element="step",
                color=color,
                alpha=0.1,
                linewidth=2,
                label=f"{label} ({len(charges):,})",
                ax=axis,
            )
        axis.set_title("Monthly charge, as a share of each group")
        axis.set_xlabel("Monthly charge (USD)")
        axis.set_ylabel("Share of group")
        axis.yaxis.set_major_formatter(PercentFormatter(100, decimals=0))
        axis.grid(axis="y")
        axis.legend(frameon=False)
        save_figure(figure, path)


def contract_tenure_heatmap(grid: pd.DataFrame, min_customers: int, path: Path) -> None:
    with plt.rc_context(STYLE):
        figure, axis = plt.subplots(figsize=(8, 3.4))
        sns.heatmap(
            grid, annot=True, fmt=".0%", cmap=BLUES, vmin=0, linewidths=2, cbar=False, ax=axis
        )
        axis.set_title("Churn rate by contract and tenure")
        axis.set_xlabel(f"Tenure in months (blank: fewer than {min_customers} customers)")
        axis.set_ylabel("")
        axis.tick_params(length=0, rotation=0)
        save_figure(figure, path)


def association_ranking(scores: pd.Series, path: Path) -> None:
    with plt.rc_context(STYLE):
        figure, axis = plt.subplots(figsize=(7.5, 5.2))
        ordered = scores.sort_values()
        labels = [readable(name) for name in ordered.index]
        axis.barh(labels, ordered, height=0.55, color=BLUE)
        _label_bar_ends(axis, ordered)
        axis.set_title("Strength of association with churn (Cramer's V)")
        axis.set_xlim(0, float(ordered.max()) * 1.12)
        axis.grid(axis="x")
        axis.tick_params(length=0)
        save_figure(figure, path)


def _label_bar_ends(axis: Axes, values: pd.Series) -> None:
    offset = float(values.max()) * 0.01
    for position, value in enumerate(values):
        axis.text(value + offset, position, f"{value:.2f}", va="center", color=INK, fontsize=9)


def readable(name: str) -> str:
    """Turn a column name into a label: "streaming_tv" becomes "Streaming TV"."""
    return name.replace("_", " ").capitalize().replace(" tv", " TV")


def save_figure(figure: Figure, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(path, dpi=130, facecolor="white")
    plt.close(figure)
