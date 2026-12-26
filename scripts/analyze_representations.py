#!/usr/bin/env python
"""PCA/t-SNE representation and CRMT gate diagnostics."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.decomposition import PCA
from sklearn.manifold import TSNE
from sklearn.metrics import silhouette_score
from sklearn.preprocessing import StandardScaler

from common import project_path


CLASSES = ("NORM", "MI", "STTC", "CD", "HYP")
MODELS = {
    "M4": "main_m4_500_multitask",
    "M6": "main_m6_crmt",
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs-dir", type=Path, default=Path("runs/formal"))
    parser.add_argument("--output-dir", type=Path, default=Path("results/posthoc/representation"))
    parser.add_argument("--seed", type=int, default=42)
    return parser.parse_args()


def label_group(labels: np.ndarray) -> np.ndarray:
    counts = labels.sum(axis=1)
    groups = np.array(["Multi-label"] * len(labels), dtype=object)
    for index in range(len(labels)):
        if counts[index] == 1:
            groups[index] = CLASSES[int(np.argmax(labels[index]))]
        elif counts[index] == 0:
            groups[index] = "Other"
    return groups


def main() -> int:
    args = parse_args()
    runs_dir = project_path(args.runs_dir)
    output_dir = project_path(args.output_dir)
    figure_dir = output_dir / "figures"
    figure_dir.mkdir(parents=True, exist_ok=True)
    coordinates = []
    summary = {}

    fig, axes = plt.subplots(1, 2, figsize=(12, 5))
    for axis, (model_name, run_name) in zip(axes, MODELS.items()):
        prediction_path = runs_dir / f"{run_name}_seed{args.seed}" / "test" / "predictions.npz"
        with np.load(prediction_path) as prediction:
            embedding = prediction["embedding"]
            labels = prediction["y_dx"]
        groups = label_group(labels)
        scaled = StandardScaler().fit_transform(embedding)
        pca = PCA(n_components=50, random_state=42)
        reduced = pca.fit_transform(scaled)
        tsne = TSNE(
            n_components=2,
            perplexity=30,
            learning_rate="auto",
            init="pca",
            random_state=42,
            max_iter=1000,
        )
        points = tsne.fit_transform(reduced)
        coordinates.append(
            pd.DataFrame(
                {
                    "model": model_name,
                    "dim1": points[:, 0],
                    "dim2": points[:, 1],
                    "label_group": groups,
                }
            )
        )
        single = groups != "Multi-label"
        summary[model_name] = {
            "explained_variance_pca50": float(pca.explained_variance_ratio_.sum()),
            "silhouette_single_label": float(
                silhouette_score(
                    reduced[single],
                    groups[single],
                )
            ),
        }
        for group in (*CLASSES, "Multi-label"):
            mask = groups == group
            axis.scatter(
                points[mask, 0],
                points[mask, 1],
                s=8,
                alpha=0.65,
                label=group,
            )
        axis.set_title(f"{model_name} shared representation")
        axis.set_xticks([])
        axis.set_yticks([])
        axis.legend(frameon=False, markerscale=2, fontsize=8)
    fig.tight_layout()
    fig.savefig(figure_dir / "tsne_representations.png", dpi=300)
    fig.savefig(figure_dir / "tsne_representations.pdf")
    plt.close(fig)
    pd.concat(coordinates, ignore_index=True).to_csv(
        output_dir / "tsne_coordinates.csv", index=False
    )

    with np.load(
        runs_dir / f"{MODELS['M6']}_seed{args.seed}" / "test" / "predictions.npz"
    ) as prediction:
        gate = prediction["gate"].reshape(-1)
        labels = prediction["y_dx"]
    gate_rows = [{"group": "all", "mean_gate": float(gate.mean()), "n": len(gate)}]
    for index, class_name in enumerate(CLASSES):
        mask = labels[:, index] == 1
        gate_rows.append(
            {
                "group": class_name,
                "mean_gate": float(gate[mask].mean()),
                "n": int(mask.sum()),
            }
        )
    gate_frame = pd.DataFrame(gate_rows)
    gate_frame.to_csv(output_dir / "gate_by_class.csv", index=False)
    fig, axis = plt.subplots(figsize=(8, 4))
    axis.hist(gate, bins=40, color="#4472c4", alpha=0.8)
    axis.set_xlabel("Fusion gate weight for 100 Hz representation")
    axis.set_ylabel("ECG count")
    axis.grid(alpha=0.2)
    fig.tight_layout()
    fig.savefig(figure_dir / "gate_distribution.png", dpi=300)
    fig.savefig(figure_dir / "gate_distribution.pdf")
    plt.close(fig)
    (output_dir / "representation_summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

