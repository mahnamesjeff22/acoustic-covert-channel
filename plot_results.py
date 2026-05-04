# plot_results.py
# takes the results.csv from benchmark.py and makes charts out of it

import os
import sys
import csv
import argparse
import random
from datetime import datetime

import matplotlib
matplotlib.use("Agg")  # no GUI needed, render to file
import matplotlib.pyplot as plt
import matplotlib.gridspec as gridspec

RESULTS_FILE = "results.csv"
OUTPUT_FILE  = "benchmark_results.png"


def load_results(filepath):
    if not os.path.exists(filepath):
        print(f"  [!] {filepath} not found - run benchmark.py first or use --sample-data")
        sys.exit(1)

    with open(filepath, "r") as f:
        reader = csv.DictReader(f)
        rows = list(reader)

    if len(rows) == 0:
        print(f"  [!] {filepath} is empty")
        sys.exit(1)

    # convert numeric fields from strings
    for row in rows:
        row["distance_m"]          = float(row.get("distance_m", 0))
        row["bit_error_rate"]      = float(row.get("bit_error_rate", 0))
        row["char_error_rate"]     = float(row.get("char_error_rate", 0))
        row["hamming_corrections"] = int(row.get("hamming_corrections", 0))
        row["total_bits"]          = int(row.get("total_bits", 0))
        row["bit_errors"]          = int(row.get("bit_errors", 0))
        row["ecc_enabled"]         = row.get("ecc_enabled", "False") == "True"
        row["effective_bps"]       = float(row.get("effective_bps", 0))

    return rows


def generate_sample_data():
    # generates realistic-looking fake data for testing the charts
    # models real behavior: error rate increases with distance,
    # ultrasonic worse than audible, ECC helps a lot
    print("  [*] generating sample data...")

    headers = [
        "timestamp", "distance_m", "noise_level", "freq_mode",
        "freq_low_hz", "freq_high_hz", "bit_duration_s",
        "ecc_enabled", "encryption_enabled",
        "expected_msg", "received_msg",
        "expected_bits", "received_bits",
        "total_bits", "bit_errors", "bit_error_rate",
        "char_errors", "char_error_rate",
        "hamming_corrections", "tx_time_s", "effective_bps"
    ]

    rows = []
    distances = [0.25, 0.5, 1.0, 1.5, 2.0, 3.0]
    test_msg = "Test1234!@"
    total_bits = len(test_msg) * 8  # 80 bits

    for dist in distances:
        for ecc in [True, False]:
            for freq_mode in ["audible", "near-ultrasonic"]:
                for trial in range(3):  # 3 trials per config
                    base_ber = 0.005 * (dist ** 1.5)

                    if freq_mode == "near-ultrasonic":
                        base_ber *= 2.5  # ultrasonic degrades faster

                    noise_factor = random.uniform(0.7, 1.3)
                    raw_ber = min(base_ber * noise_factor, 0.5)
                    raw_errors = int(raw_ber * total_bits)

                    if ecc:
                        correctable = total_bits // 7
                        corrections = min(raw_errors, correctable)
                        effective_errors = max(0, raw_errors - corrections)
                    else:
                        corrections = 0
                        effective_errors = raw_errors

                    effective_ber = effective_errors / total_bits
                    char_errors = min(len(test_msg), effective_errors // 2)
                    cer = char_errors / len(test_msg)

                    noise = random.choice(["quiet", "moderate"])
                    freq_low = 1000 if freq_mode == "audible" else 14000
                    freq_high = 2000 if freq_mode == "audible" else 15000

                    rows.append([
                        datetime.now().isoformat(),
                        dist, noise, freq_mode,
                        freq_low, freq_high, 0.1,
                        ecc, True,
                        test_msg, test_msg[:len(test_msg) - char_errors],
                        "", "",
                        total_bits, effective_errors, round(effective_ber, 6),
                        char_errors, round(cer, 6),
                        corrections, 8.0, 10.0
                    ])

    with open(RESULTS_FILE, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(headers)
        writer.writerows(rows)

    print(f"  [+] wrote {len(rows)} rows to {RESULTS_FILE}")


def plot_ber_vs_distance(ax, data):
    # line chart: BER vs distance, separate lines for ECC on/off
    groups = {}
    for row in data:
        key = (row["distance_m"], row["ecc_enabled"])
        groups.setdefault(key, []).append(row["bit_error_rate"])

    for ecc_val, label, color, marker in [
        (True,  "With Hamming ECC",  "#2ecc71", "o"),
        (False, "Without ECC",       "#e74c3c", "s"),
    ]:
        distances = sorted(set(k[0] for k in groups if k[1] == ecc_val))
        avg_bers = [
            sum(groups[(d, ecc_val)]) / len(groups[(d, ecc_val)])
            for d in distances if (d, ecc_val) in groups
        ]
        if distances:
            ax.plot(distances, avg_bers, marker=marker, label=label,
                    color=color, linewidth=2, markersize=8)

    ax.set_xlabel("Distance (meters)", fontsize=11)
    ax.set_ylabel("Bit Error Rate", fontsize=11)
    ax.set_title("BER vs. Distance", fontsize=13, fontweight="bold")
    ax.legend(fontsize=9)
    ax.grid(True, alpha=0.3)
    ax.set_ylim(bottom=0)


def plot_ecc_comparison(ax, data):
    # grouped bar chart comparing BER with/without ECC at each distance
    distances = sorted(set(row["distance_m"] for row in data))
    ecc_on_bers, ecc_off_bers = [], []

    for d in distances:
        on_vals  = [r["bit_error_rate"] for r in data if r["distance_m"] == d and r["ecc_enabled"]]
        off_vals = [r["bit_error_rate"] for r in data if r["distance_m"] == d and not r["ecc_enabled"]]
        ecc_on_bers.append(sum(on_vals) / len(on_vals) if on_vals else 0)
        ecc_off_bers.append(sum(off_vals) / len(off_vals) if off_vals else 0)

    x = range(len(distances))
    width = 0.35

    ax.bar([i - width/2 for i in x], ecc_off_bers, width, label="Without ECC", color="#e74c3c", alpha=0.85)
    ax.bar([i + width/2 for i in x], ecc_on_bers,  width, label="With Hamming ECC", color="#2ecc71", alpha=0.85)

    ax.set_xlabel("Distance (meters)", fontsize=11)
    ax.set_ylabel("Avg Bit Error Rate", fontsize=11)
    ax.set_title("ECC Impact on Error Rate", fontsize=13, fontweight="bold")
    ax.set_xticks(list(x))
    ax.set_xticklabels([f"{d}m" for d in distances])
    ax.legend(fontsize=9)
    ax.grid(True, axis="y", alpha=0.3)


def plot_freq_comparison(ax, data):
    # compare audible vs near-ultrasonic BER
    distances = sorted(set(row["distance_m"] for row in data))
    freq_modes = sorted(set(row.get("freq_mode", "audible") for row in data))

    if len(freq_modes) < 2:
        ax.text(0.5, 0.5, "only one frequency mode tested",
                ha="center", va="center", fontsize=11, transform=ax.transAxes)
        ax.set_title("Audible vs. Near-Ultrasonic", fontsize=13, fontweight="bold")
        return

    colors = {"audible": "#3498db", "near-ultrasonic": "#e67e22", "ultrasonic": "#9b59b6"}
    x = range(len(distances))
    width = 0.35
    offsets = [-width/2, width/2]

    for idx, mode in enumerate(freq_modes[:2]):
        bers = []
        for d in distances:
            vals = [r["bit_error_rate"] for r in data
                    if r["distance_m"] == d and r.get("freq_mode") == mode]
            bers.append(sum(vals) / len(vals) if vals else 0)

        ax.bar([i + offsets[idx] for i in x], bers, width,
               label=mode.replace("-", " ").title(),
               color=colors.get(mode, "#95a5a6"), alpha=0.85)

    ax.set_xlabel("Distance (meters)", fontsize=11)
    ax.set_ylabel("Avg Bit Error Rate", fontsize=11)
    ax.set_title("Audible vs. Near-Ultrasonic", fontsize=13, fontweight="bold")
    ax.set_xticks(list(x))
    ax.set_xticklabels([f"{d}m" for d in distances])
    ax.legend(fontsize=9)
    ax.grid(True, axis="y", alpha=0.3)


def plot_summary_table(ax, data):
    ax.axis("off")
    ax.set_title("Summary Statistics", fontsize=13, fontweight="bold", pad=20)

    configs = {}
    for row in data:
        key = (row.get("freq_mode", "audible"), row["ecc_enabled"])
        configs.setdefault(key, []).append(row)

    table_data = []
    for (freq_mode, ecc), rows in sorted(configs.items()):
        avg_ber = sum(r["bit_error_rate"] for r in rows) / len(rows)
        avg_cer = sum(r["char_error_rate"] for r in rows) / len(rows)
        total_corrections = sum(r["hamming_corrections"] for r in rows)
        min_dist = min(r["distance_m"] for r in rows)
        max_dist = max(r["distance_m"] for r in rows)

        table_data.append([
            freq_mode.replace("-", " ").title(),
            "ON" if ecc else "OFF",
            f"{avg_ber:.4f}",
            f"{avg_cer:.4f}",
            str(total_corrections),
            f"{min_dist}-{max_dist}m",
            str(len(rows)),
        ])

    col_labels = ["Freq Mode", "ECC", "Avg BER", "Avg CER", "Corrections", "Range", "Trials"]
    table = ax.table(cellText=table_data, colLabels=col_labels, loc="center", cellLoc="center")
    table.auto_set_font_size(False)
    table.set_fontsize(9)
    table.scale(1.0, 1.8)

    for j in range(len(col_labels)):
        table[0, j].set_facecolor("#34495e")
        table[0, j].set_text_props(color="white", fontweight="bold")

    for i in range(1, len(table_data) + 1):
        color = "#ecf0f1" if i % 2 == 0 else "white"
        for j in range(len(col_labels)):
            table[i, j].set_facecolor(color)


def generate_charts():
    data = load_results(RESULTS_FILE)
    print(f"  [*] loaded {len(data)} results from {RESULTS_FILE}")

    fig = plt.figure(figsize=(14, 10))
    fig.suptitle("Acoustic Covert Channel - Benchmark Results",
                 fontsize=16, fontweight="bold", y=0.98)

    gs = gridspec.GridSpec(2, 2, hspace=0.35, wspace=0.3,
                           left=0.08, right=0.95, top=0.92, bottom=0.06)

    plot_ber_vs_distance(fig.add_subplot(gs[0, 0]), data)
    plot_ecc_comparison(fig.add_subplot(gs[0, 1]), data)
    plot_freq_comparison(fig.add_subplot(gs[1, 0]), data)
    plot_summary_table(fig.add_subplot(gs[1, 1]), data)

    plt.savefig(OUTPUT_FILE, dpi=150, bbox_inches="tight")
    print(f"  [+] saved to {OUTPUT_FILE}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="generate benchmark charts")
    parser.add_argument("--sample-data", action="store_true",
                        help="generate fake data for testing (no real benchmarks needed)")
    args = parser.parse_args()

    print("=" * 55)
    print("  BENCHMARK - CHART GENERATOR")
    print("=" * 55)

    if args.sample_data:
        generate_sample_data()

    generate_charts()
