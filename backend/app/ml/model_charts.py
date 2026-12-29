"""Charts for the model report."""

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.ticker import PercentFormatter
from sklearn.metrics import precision_recall_curve

from app.ml.charts import BLUE, INK, MUTED, ORANGE, STYLE, readable, save_figure

SERIES = [BLUE, ORANGE, "#00b894", "#f2a600"]
RED = "#ec4647"


def precision_recall(outcome: np.ndarray, scores: dict[str, np.ndarray], path: Path) -> None:
    with plt.rc_context(STYLE):
        figure, axis = plt.subplots(figsize=(7.5, 4.6))
        for (label, probability), color in zip(scores.items(), SERIES, strict=False):
            precision, recall, _ = precision_recall_curve(outcome, probability)
            axis.plot(recall[:-1], precision[:-1], color=color, linewidth=2, label=label)
        base = float(np.mean(outcome))
        axis.axhline(base, color=MUTED, linewidth=1.5, linestyle=(0, (4, 3)))
        axis.text(0.01, base + 0.015, f"Choosing at random: {base:.0%}", color=MUTED)
        axis.set_title("Precision and recall at every threshold (cross-validation)")
        axis.set_xlabel("Recall: share of churners found")
        axis.set_ylabel("Precision: share of contacts who churn")
        axis.set_ylim(0, 1.02)
        axis.xaxis.set_major_formatter(PercentFormatter(1, decimals=0))
        axis.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
        axis.grid()
        axis.legend(frameon=False)
        save_figure(figure, path)


def calibration(table: pd.DataFrame, title: str, path: Path) -> None:
    with plt.rc_context(STYLE):
        figure, axis = plt.subplots(figsize=(5.4, 4.8))
        axis.plot([0, 1], [0, 1], color=MUTED, linewidth=1.5, linestyle=(0, (4, 3)))
        axis.text(0.84, 0.95, "Perfect", color=MUTED, ha="right")
        axis.plot(table["predicted"], table["observed"], color=BLUE, linewidth=2, marker="o", ms=8)
        axis.set_title(title)
        axis.set_xlabel("Predicted churn probability")
        axis.set_ylabel("Observed churn rate")
        axis.set_xlim(0, 1)
        axis.set_ylim(0, 1)
        axis.xaxis.set_major_formatter(PercentFormatter(1, decimals=0))
        axis.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
        axis.grid()
        save_figure(figure, path)


def threshold_cost(costs: pd.Series, chosen: float, path: Path) -> None:
    with plt.rc_context(STYLE):
        figure, axis = plt.subplots(figsize=(7.5, 4))
        axis.plot(costs.index, costs, color=BLUE, linewidth=2)
        axis.plot([chosen], [costs[chosen]], "o", ms=9, color=BLUE, mec="white", mew=2)
        axis.annotate(
            f"Lowest cost at {chosen:.0%}",
            (chosen, costs[chosen]),
            xytext=(0, -20),
            textcoords="offset points",
            ha="center",
            color=INK,
        )
        axis.set_title("Average cost per customer at each threshold")
        axis.set_xlabel("Contact customers at or above this probability")
        axis.set_ylabel("Cost (1 = one unneeded contact)")
        axis.xaxis.set_major_formatter(PercentFormatter(1, decimals=0))
        axis.set_ylim(0, float(costs.max()) * 1.05)
        axis.grid()
        save_figure(figure, path)


def importance(values: pd.Series, path: Path) -> None:
    with plt.rc_context(STYLE):
        figure, axis = plt.subplots(figsize=(7.5, 4.8))
        ordered = values.sort_values()
        axis.barh([readable(name) for name in ordered.index], ordered, height=0.55, color=BLUE)
        axis.set_title("How much each feature moves the score, on average")
        axis.set_xlabel("Average size of SHAP contribution")
        axis.grid(axis="x")
        axis.tick_params(length=0)
        save_figure(figure, path)


def one_customer(contributions: pd.Series, values: pd.Series, title: str, path: Path) -> None:
    """Bars to the right raised this customer's risk score, bars to the left lowered it."""
    strongest = contributions.abs().nlargest(8).index
    ordered = contributions[strongest].sort_values()
    labels = [f"{readable(name)}: {values[name]}" for name in ordered.index]
    with plt.rc_context(STYLE):
        figure, axis = plt.subplots(figsize=(8, 4))
        colors = [RED if value > 0 else BLUE for value in ordered]
        axis.barh(labels, ordered, height=0.55, color=colors)
        axis.axvline(0, color=MUTED, linewidth=1)
        axis.set_title(title)
        axis.set_xlabel("Lowers risk (blue)  |  raises risk (red)")
        axis.grid(axis="x")
        axis.tick_params(length=0)
        save_figure(figure, path)
