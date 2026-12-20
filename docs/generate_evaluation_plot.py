"""Regenerate the README evaluation chart from the saved classifier metrics."""

import csv
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator
import numpy as np


ROOT = Path(__file__).resolve().parents[1]
MODEL_DIR = ROOT / "models" / "classification"


def main():
    with (MODEL_DIR / "results.csv").open(newline="", encoding="utf-8") as file:
        history = list(csv.DictReader(file))
    with (MODEL_DIR / "test_metrics.json").open(encoding="utf-8") as file:
        metrics = json.load(file)

    epochs = [int(row["epoch"]) for row in history]
    accuracy = [float(row["metrics/accuracy_top1"]) * 100 for row in history]
    classes = ["labeled", "unlabeled"]
    confusion = metrics["confusion_actual_by_predicted"]
    counts = np.array([[confusion[actual][predicted] for predicted in classes] for actual in classes])

    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11, "text.color": "#152a3c"})
    fig, (history_ax, test_ax) = plt.subplots(1, 2, figsize=(12, 4.7), gridspec_kw={"width_ratios": [1.7, 1]})
    fig.patch.set_facecolor("#f7fafc")
    fig.suptitle("Bottle label classifier · Evaluation", fontsize=17, fontweight="bold", x=0.08, ha="left")

    history_ax.set_title("Validation top-1 accuracy", loc="left", fontsize=13, fontweight="bold", pad=15)
    history_ax.plot(epochs, accuracy, color="#087f75", linewidth=2.5, marker="o", markersize=5)
    history_ax.fill_between(epochs, accuracy, color="#0f766e", alpha=0.07)
    history_ax.set(xlabel="Epoch", ylabel="Accuracy (%)", ylim=(max(0, min(accuracy) - 5), 102))
    history_ax.xaxis.set_major_locator(MaxNLocator(nbins=12, integer=True))
    history_ax.grid(axis="y", alpha=0.22)
    history_ax.spines[["top", "right"]].set_visible(False)
    history_ax.set_facecolor("#f7fafc")
    history_ax.tick_params(colors="#354b60")

    test_accuracy = metrics["top1_accuracy"] * 100
    test_ax.set_title(f"Held-out test · {test_accuracy:.2f}%", loc="left", fontsize=13, fontweight="bold", pad=15)
    test_ax.imshow(counts, cmap="GnBu", vmin=0, vmax=max(counts.max(), 1))
    test_ax.set(xticks=[0, 1], xticklabels=classes, yticks=[0, 1], yticklabels=classes,
                xlabel="Predicted class", ylabel="Actual class")
    test_ax.tick_params(length=0, colors="#354b60")
    for row, column in np.ndindex(counts.shape):
        color = "#ffffff" if counts[row, column] > counts.max() / 2 else "#152a3c"
        test_ax.text(column, row, str(counts[row, column]), ha="center", va="center",
                     fontweight="bold", fontsize=23, color=color)
    for spine in test_ax.spines.values():
        spine.set_visible(False)

    fig.text(0.08, 0.035, f"Test set: {metrics['correct']} correct / {metrics['total']} held-out bottle crops",
             fontsize=10, color="#526779")
    fig.subplots_adjust(left=0.08, right=0.96, top=0.78, bottom=0.18, wspace=0.40)
    output = ROOT / "docs" / "assets" / "model-evaluation.png"
    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output, dpi=170, facecolor=fig.get_facecolor())
    plt.close(fig)


if __name__ == "__main__":
    main()
