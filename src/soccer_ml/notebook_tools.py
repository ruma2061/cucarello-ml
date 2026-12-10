"""Shared plots and binary classification diagnostics for the modeling notebooks."""

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.metrics import (
    accuracy_score, average_precision_score, confusion_matrix, ConfusionMatrixDisplay,
    f1_score, recall_score,
)


def metrics(y, predictions, scores):
    return {
        "macro F1": f1_score(y, predictions, labels=[0, 1], average="macro", zero_division=0),
        "macro recall": recall_score(y, predictions, labels=[0, 1], average="macro", zero_division=0),
        "accuracy": accuracy_score(y, predictions),
        "average precision": average_precision_score(y, scores) if np.any(y) else np.nan,
    }


def plot_cohort(year, target, title):
    summary = pd.DataFrame({"year": year, "positive": target}).groupby("year").positive.agg(["size", "mean"])
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.4), layout="constrained")
    axes[0].bar(summary.index, summary["size"], color="#267879")
    axes[1].plot(summary.index, summary["mean"], marker="o", color="#9d4a26")
    for axis, label in zip(axes, ["Observations", "Positive fraction"]):
        axis.set(xlabel="Season start year", ylabel=label)
    fig.suptitle(title)
    plt.show()


def plot_results(results, truth, predicted, title):
    fig, (bars, matrix) = plt.subplots(1, 2, figsize=(11, 4), layout="constrained")
    results[["macro F1", "average precision"]].plot.barh(ax=bars, color=["#267879", "#d08a52"])
    bars.set(xlabel="Held-out score", xlim=(0, 1), ylabel="")
    ConfusionMatrixDisplay(confusion_matrix(truth, predicted, labels=[0, 1])).plot(
        ax=matrix, colorbar=False, cmap="Blues", values_format="d")
    matrix.set_title(title)
    plt.show()
