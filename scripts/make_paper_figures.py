"""Light-background, column-width figures for the manuscript -> paper/figures/*.pdf and *.png.

    python scripts/make_paper_figures.py            # every figure whose input exists

Inputs: results/soft/test_runs.csv (Amendment A), results/soft_quantum/test_runs.csv and
noise_summary.json (Amendment B), results/hardware/analysis.json (IBM run).
Colours: validated reference categorical order (blue, orange, aqua, violet) + gray for references.
"""
from __future__ import annotations

import csv
import json
import pathlib

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "paper" / "figures"
BLUE, ORANGE, AQUA, VIOLET, GRAY = "#257de0", "#f47230", "#00b894", "#6a4ce2", "#8a8a8a"
INK, MUTED, GRID = "#191919", "#666666", "#e3e3e3"
COL_W = 3.5   # IEEE column width, inches


def style():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({
        "figure.facecolor": "white", "axes.facecolor": "white", "savefig.facecolor": "white",
        "axes.edgecolor": "#bdbdbd", "axes.labelcolor": INK, "text.color": INK,
        "xtick.color": MUTED, "ytick.color": MUTED, "grid.color": GRID, "grid.linewidth": 0.6,
        "axes.grid": True, "axes.axisbelow": True, "axes.spines.top": False, "axes.spines.right": False,
        "font.family": "DejaVu Sans", "font.size": 7.5, "axes.titlesize": 8, "axes.titleweight": "bold",
        "axes.titlelocation": "left", "axes.labelsize": 7.5, "legend.fontsize": 6.8, "legend.frameon": False,
        "lines.linewidth": 1.4, "lines.markersize": 4.5, "pdf.fonttype": 42,
    })
    return plt


def save(fig, name):
    OUT.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT / f"{name}.pdf", bbox_inches="tight")
    fig.savefig(OUT / f"{name}.png", dpi=300, bbox_inches="tight")
    print("wrote", OUT / f"{name}.pdf")


def read(path):
    with open(path) as f:
        return list(csv.DictReader(f))


def key(r):
    return (r["case_id"], r["k"], r["outlier_rate"], r["n_used"], r["seed"])


def boot(d, n=2000, seed=0):
    rng = np.random.default_rng(seed)
    m = d[rng.integers(0, len(d), (n, len(d)))].mean(1)
    return d.mean(), *np.percentile(m, [2.5, 97.5])


def fig_soft_vs_ransac():
    """Amendment A: (a) mean held-out TRE by candidates per landmark; (b) paired difference."""
    path = ROOT / "results" / "soft" / "test_runs.csv"
    if not path.exists():
        return
    rows = read(path)
    plt = style()
    ks = [2, 3, 5, 10]
    series = [("exact", "Exact max clique", VIOLET, (0, (3, 2))), ("ransac_adaptive", "RANSAC (adaptive)", ORANGE, "-"),
              ("soft_disp", "Soft QUBO + disp.", BLUE, "-")]
    fig, (a, b) = plt.subplots(1, 2, figsize=(COL_W * 2, 2.3), gridspec_kw={"width_ratios": [1.15, 1]})
    for s, lab, c, ls in series:
        ys = [np.mean([float(r["tre"]) for r in rows if r["solver"] == s and int(r["k"]) == k]) for k in ks]
        a.plot(range(len(ks)), ys, color=c, ls=ls, marker="o", label=lab, markeredgecolor="white", markeredgewidth=1)
    orc = [np.mean([float(r["tre_oracle"]) for r in rows if r["solver"] == "naive" and int(r["k"]) == k]) for k in ks]
    a.plot(range(len(ks)), orc, color=GRAY, lw=1, ls=(0, (1, 1.5)), label="Oracle (true matches)")
    a.set_xticks(range(len(ks)), [str(k) for k in ks])
    a.set_xlabel("Candidate matches per landmark (k)")
    a.set_ylabel("Mean held-out TRE (mm)")
    a.set_title("(a) Error by matcher ambiguity")
    a.legend(loc="upper left", ncol=2)
    lo_y = min(orc) - 0.1
    a.set_ylim(lo_y, a.get_ylim()[1] + 0.25)
    # (b) paired difference soft_disp - ransac_adaptive with 95% CI
    A = {key(r): float(r["tre"]) for r in rows if r["solver"] == "soft_disp"}
    B = {key(r): float(r["tre"]) for r in rows if r["solver"] == "ransac_adaptive"}
    labels, means, los, his = [], [], [], []
    for k in ks + ["all"]:
        ks_ = [kk for kk in A if (k == "all" or int(kk[1]) == k)]
        m, lo, hi = boot(np.array([A[kk] - B[kk] for kk in ks_]))
        labels.append("All" if k == "all" else f"k = {k}")
        means.append(m), los.append(lo), his.append(hi)
    y = np.arange(len(labels))[::-1]
    b.axvline(0, color=MUTED, lw=0.8)
    for yi, m, lo, hi, lab in zip(y, means, los, his, labels):
        col = BLUE if hi < 0 else GRAY
        b.plot([lo, hi], [yi, yi], color=col, lw=1.6, solid_capstyle="round")
        b.plot(m, yi, "o", color=col, markeredgecolor="white", markeredgewidth=1, ms=5.5 if lab == "All" else 4.5)
        b.text(0.03, yi, f"{m:+.3f}", va="center", fontsize=6.5, color=INK)
    b.set_yticks(y, labels)
    b.set_xlabel("Soft QUBO − RANSAC (mm, 95% CI)  ←  soft better")
    b.set_title("(b) Paired difference, test patients")
    b.grid(axis="y", visible=False)
    b.set_xlim(min(los) - 0.03, 0.12)
    fig.tight_layout(w_pad=2.0)
    save(fig, "fig_soft_vs_ransac")
    plt.close(fig)


def fig_charge():
    """The soft penalty: 0 inside tolerance, linear ramp, then the hard penalty P."""
    plt = style()
    z = np.linspace(0, 2.6, 400)
    P, g = 2.1, 0.5
    c = np.where(z <= 1, 0, np.where(z <= 2, g * (z - 1), P))
    fig, ax = plt.subplots(figsize=(COL_W, 1.7))
    ax.plot(z[z <= 2], c[z <= 2], color=BLUE, label="Soft QUBO (this work)")
    ax.plot(z[z > 2], c[z > 2], color=BLUE)
    ax.plot([2, 2], [g, P], color=BLUE, lw=0.8, ls=(0, (1, 1.5)))
    hard = np.where(z <= 1, 0, P)
    ax.plot(z, hard, color=ORANGE, ls=(0, (3, 2)), label="Hard clique (ban)")
    ax.set_xlabel("Violation z  (pair distortion ÷ tolerance)")
    ax.set_ylabel("Pair cost")
    ax.set_yticks([0, g, P], ["0", "γ = 0.5", "P"])
    ax.set_xticks([0, 1, 2], ["0", "1", "2"])
    ax.legend(loc="center left")
    ax.set_title("Graded penalty instead of a ban")
    fig.tight_layout()
    save(fig, "fig_charge")
    plt.close(fig)


def fig_soft_quantum():
    """Amendment B: by size, share of instances whose best shot is the exact soft optimum, and per-shot rate."""
    path = ROOT / "results" / "soft_quantum" / "test_runs.csv"
    if not path.exists():
        return
    rows = read(path)
    plt = style()
    sizes = sorted({int(r["qubits"]) for r in rows if r["solver"] == "qaoa"})
    series = [("qaoa", "QAOA (p = 3)", BLUE), ("danneal", "Digitized anneal", ORANGE), ("sa", "Simulated annealing", AQUA),
              ("random", "Random bitstrings", GRAY)]
    fig, (a, b) = plt.subplots(1, 2, figsize=(COL_W * 2, 2.2))
    for s, lab, c in series:
        ys_best = [np.mean([float(r["raw_opt"]) for r in rows if r["solver"] == s and int(r["qubits"]) == m]) for m in sizes]
        ys_shot = [np.mean([float(r["p_opt"]) for r in rows if r["solver"] == s and int(r["qubits"]) == m]) for m in sizes]
        ls = (0, (3, 2)) if s == "random" else "-"
        a.plot(sizes, ys_best, color=c, ls=ls, marker="o", label=lab, markeredgecolor="white", markeredgewidth=1)
        keep = [i for i, v in enumerate(ys_shot) if v > 0]      # a rate of 0 cannot sit on a log axis
        b.plot([sizes[i] for i in keep], [ys_shot[i] for i in keep], color=c, ls=ls, marker="o", label=lab,
               markeredgecolor="white", markeredgewidth=1)
        zeros = [sizes[i] for i, v in enumerate(ys_shot) if v == 0]
        if zeros:
            b.annotate(f"{lab.split()[0]}: none in 2048 shots at {zeros[0]}–{zeros[-1]} qubits",
                       (sizes[-1], 1.25e-4), ha="right", fontsize=5.8, color=MUTED)
    for s, lab, c in series[:2]:
        ys_hi = [np.mean([float(r["raw_opt_hi"]) for r in rows if r["solver"] == s and int(r["qubits"]) == m]) for m in sizes]
        a.plot(sizes, ys_hi, color=c, ls=(0, (1, 1.2)), marker="o", mfc="white", markeredgecolor=c,
               label=f"{lab.split(' (')[0]}, 8192 shots")
    a.set_ylim(-0.03, 1.05)
    a.set_ylabel("Instances: best shot is optimal")
    a.set_title("(a) Does the best shot hit the optimum?")
    b.set_yscale("log")
    b.set_ylim(8e-5, 2)
    b.set_ylabel("Shots at the exact optimum")
    b.set_title("(b) Per-shot optimum rate")
    for ax in (a, b):
        ax.set_xticks(sizes)
        ax.set_xlabel("Qubits (soft QUBO variables)")
    a.legend(loc="lower left", fontsize=6)
    fig.tight_layout(w_pad=2.0)
    save(fig, "fig_soft_quantum")
    plt.close(fig)


def fig_soft_noise():
    path = ROOT / "results" / "soft_quantum" / "noise_summary.json"
    if not path.exists():
        return
    d = json.loads(path.read_text())["by_qubits"]
    plt = style()
    modes = [("qaoa_p1", "QAOA p = 1"), ("anneal_shallow", "Anneal p = 2"), ("anneal_deep", "Anneal deep")]
    sizes = sorted(d, key=int)
    fig, axes = plt.subplots(1, len(sizes), figsize=(COL_W * 2, 2.0), sharey=True)
    axes = np.atleast_1d(axes)
    x = np.arange(len(modes))
    for ax, m in zip(axes, sizes):
        ideal = [d[m][f"{k}_ideal"]["p_optimal"] for k, _ in modes]
        noisy = [d[m][f"{k}_noisy"]["p_optimal"] for k, _ in modes]
        for i in range(len(modes)):                       # ideal -> noisy, one arrow-free segment per solver
            ax.plot([x[i] - 0.09, x[i] + 0.09], [ideal[i], noisy[i]], color=GRAY, lw=1, zorder=1)
        ax.scatter(x - 0.09, ideal, s=34, color=BLUE, edgecolor="white", linewidth=1, zorder=3, label="Ideal simulator")
        ax.scatter(x + 0.09, noisy, s=34, color=ORANGE, marker="D", edgecolor="white", linewidth=1, zorder=3,
                   label="Heron noise model")
        ax.axhline(d[m]["random_p_optimal"], color=GRAY, ls=(0, (3, 2)), lw=1, label="Random guessing", zorder=0)
        ax.set_xticks(x, [lab for _, lab in modes])
        ax.set_xlim(-0.5, len(modes) - 0.5)
        ax.set_title(f"{m} qubits")
        ax.set_yscale("log")
        ax.grid(axis="x", visible=False)
    axes[0].set_ylabel("Shots at the exact optimum")
    h, l = axes[0].get_legend_handles_labels()
    fig.legend(h, l, loc="upper center", ncol=3, frameon=False, bbox_to_anchor=(0.5, 1.02))
    fig.tight_layout(rect=(0, 0, 1, 0.9))
    save(fig, "fig_soft_noise")
    plt.close(fig)


def fig_hardware():
    path = ROOT / "results" / "hardware" / "analysis.json"
    if not path.exists():
        return
    h = json.loads(path.read_text())["by_mode"]
    plt = style()
    modes = [("qaoa_p1", "QAOA p = 1"), ("anneal_shallow", "Anneal p = 2"), ("anneal_deep", "Anneal deep")]
    legs = [("ideal", "Ideal simulator", BLUE), ("noise_model", "Heron noise model", VIOLET),
            ("hardware_raw", "ibm_fez, raw", ORANGE), ("hardware_mitigated", "ibm_fez, DD + twirling", AQUA)]
    fig, ax = plt.subplots(figsize=(COL_W, 2.1))
    x = np.arange(len(modes))
    w = 0.2
    for i, (k, lab, c) in enumerate(legs):
        ax.bar(x + (i - 1.5) * w, [h[m][k] for m, _ in modes], w * 0.92, color=c, label=lab)
    ax.axhline(h["qaoa_p1"]["random"], color=GRAY, ls=(0, (3, 2)), lw=1, label="Random guessing")
    ax.set_xticks(x, [lab for _, lab in modes])
    ax.set_ylabel("Shots that are consistent sets")
    ax.set_ylim(0, 1.08)
    ax.grid(axis="x", visible=False)
    ax.legend(loc="upper left", ncol=2, fontsize=6)
    ax.set_title("Real hardware vs simulation (max-clique QUBO)")
    fig.tight_layout()
    save(fig, "fig_hardware")
    plt.close(fig)


if __name__ == "__main__":
    fig_charge()
    fig_soft_vs_ransac()
    fig_hardware()
    fig_soft_quantum()
    fig_soft_noise()
