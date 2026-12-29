#!/usr/bin/env python3
"""Summarize NVIDIA Fermi sensor columns in an operator-provided HWiNFO CSV.

This exports aggregate sensor values and relative intervals only. No raw rows,
local device identifiers, absolute timestamps or other adapters are exported.
The clock/load observations do not validate compute output, timing or P-state IDs.
"""
import argparse
import csv
from datetime import datetime
import json
from pathlib import Path
import statistics


def groups(indices):
    runs = []
    for i in indices:
        if runs and runs[-1][-1] == i - 1:
            runs[-1].append(i)
        else:
            runs.append([i])
    return runs


def summarize(path):
    with path.open(encoding="cp1252", errors="replace", newline="") as f:
        reader = csv.reader(f)
        header = next(reader)
        rows = [r for r in reader if len(r) == len(header) and r[0] not in ("", "Date")]
    # The NVIDIA block is identified by the Fermi-specific shader-clock and load
    # fields; use the nearest earlier duplicate names, not the Radeon block.
    def unique(name):
        found = [i for i, label in enumerate(header) if label == name]
        if len(found) != 1:
            raise ValueError(f"Expected one {name}")
        return found[0]
    shader_i = unique("GPU Shader Clock [MHz]")
    load_i = unique("GPU Core Load [%]")
    def closest_before(name, before):
        return max(i for i, label in enumerate(header) if label == name and i < before)
    core_i = closest_before("GPU Clock [MHz]", shader_i)
    temp_i = closest_before("GPU Temperature [°C]", core_i)
    voltage_i = closest_before("GPU Core Voltage [V]", core_i)
    fan_i = closest_before("GPU Fan [RPM]", core_i)
    times = [datetime.strptime(r[0] + " " + r[1], "%d.%m.%Y %H:%M:%S.%f") for r in rows]
    elapsed = [(t - times[0]).total_seconds() for t in times]
    steps = [b - a for a, b in zip(elapsed, elapsed[1:])]
    if len(rows) < 2 or any(x <= 0 for x in steps):
        raise ValueError("Expected strictly increasing sensor sample timestamps")
    values = lambda i: [float(r[i]) for r in rows]
    core, shader, load, temp, volt, fan = map(values, [core_i, shader_i, load_i, temp_i, voltage_i, fan_i])
    high = [i for i, c in enumerate(core) if c >= 999]
    high_load = [i for i in high if load[i] >= 90]
    ranges = groups(high)
    final = len(rows)
    while final and core[final - 1] == 405:
        final -= 1
    suffix = load[final:]
    second_sum = lambda ids: round(sum(steps[i] for i in ids if i < len(steps)), 3)
    return {
        "schema": 1,
        "source": "Operator-provided HWiNFO NVIDIA sensor CSV, test on 2026-12-28 local date. Aggregate only.",
        "samples": len(rows),
        "duration_seconds": round(elapsed[-1], 3),
        "median_sample_interval_seconds": round(statistics.median(steps), 3),
        "peak_core_mhz": max(core),
        "peak_shader_mhz": max(shader),
        "high_clock_threshold_mhz": 999,
        "peak_clock_sample_count": len(high),
        "peak_clock_sampled_seconds_approx": second_sum(high),
        "peak_clock_at_least_90_percent_load_samples": len(high_load),
        "peak_clock_at_least_90_percent_load_seconds_approx": second_sum(high_load),
        "peak_clock_load_max_percent": max(load[i] for i in high),
        "peak_clock_high_load_reported_core_voltage_median_v": statistics.median(volt[i] for i in high_load),
        "peak_clock_high_load_temperature_c_min": min(temp[i] for i in high_load),
        "peak_clock_high_load_temperature_c_max": max(temp[i] for i in high_load),
        "temperature_reported_c_min": min(temp),
        "temperature_reported_c_max": max(temp),
        "fan_reported_rpm_median": statistics.median(fan),
        "peak_clock_intervals_seconds": [[round(elapsed[g[0]], 3), round(elapsed[g[-1]], 3)] for g in ranges],
        "longest_contiguous_peak_clock_observed_seconds": round(max(elapsed[g[-1]]-elapsed[g[0]] for g in ranges),3),
        "final_405_mhz_start_offset_seconds": round(elapsed[final],3),
        "final_405_mhz_observed_seconds": round(elapsed[-1]-elapsed[final],3),
        "final_405_mhz_median_load_percent": statistics.median(suffix),
        "limitations": [
            "Relative time and sample-based estimates, not continuous proof of clock residency.",
            "The operator reported a P3 lockout; the log contains no explicit P-state ID.",
            "GPU timing and numerical correctness require separate benchmark validation.",
            "Power sensors are implausible or uncalibrated. No board-power or VRM temperature claim.",
        ],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    args = parser.parse_args()
    print(json.dumps(summarize(args.csv), indent=2, ensure_ascii=False))
