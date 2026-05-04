# defender.py - acoustic anomaly detector (the defense side)
# monitors the mic in real time and alerts if it detects FSK-like patterns
#
# detection logic:
#   1. record audio in short windows
#   2. FFT each chunk, find which frequency band has the most energy
#   3. if two bands keep alternating dominance = FSK signature
#   4. track a suspicion score, alert when it crosses threshold
#
# usage:
#   python defender.py                  <- monitor with defaults
#   python defender.py --threshold 8    <- need more evidence before alerting
#   python defender.py --verbose        <- show per-chunk FFT breakdown
#
# run this on the machine you want to protect (not the attacker's machine)
# think of it like an IDS but for audio
#
# needs: pip install numpy sounddevice

import sys
import time
import argparse
from datetime import datetime

import numpy as np
import sounddevice as sd

from config import SAMPLE_RATE, BIT_DURATION


# detection params
CHUNK_DURATION   = 0.1       # 100ms windows, same as bit duration
BAND_WIDTH       = 200       # Hz per frequency band
SCAN_RANGE_LOW   = 500       # start of scan range
SCAN_RANGE_HIGH  = 22000     # end of scan range (covers ultrasonic too)
ALERT_THRESHOLD  = 10        # suspicion score needed to trigger alert
SCORE_INCREMENT  = 2         # added per suspicious chunk
SCORE_DECAY      = 1         # removed per clean chunk
SCORE_MAX        = 30
DOMINANCE_RATIO  = 3.0       # dominant band must have 3x average energy to count


def analyze_chunk(chunk):
    # run FFT, find which frequency band dominates
    # returns info about the dominant frequency and whether it looks tonal vs noise
    fft_mag = np.abs(np.fft.rfft(chunk))
    freqs   = np.fft.rfftfreq(len(chunk), d=1.0 / SAMPLE_RATE)

    bands = []
    band_start = SCAN_RANGE_LOW
    while band_start + BAND_WIDTH <= SCAN_RANGE_HIGH:
        center = band_start + BAND_WIDTH / 2
        mask = (freqs >= band_start) & (freqs < band_start + BAND_WIDTH)
        energy = np.sum(fft_mag[mask]) if np.any(mask) else 0.0
        bands.append((center, energy))
        band_start += BAND_WIDTH

    if not bands:
        return {"bands": [], "dominant_freq": 0, "dominant_energy": 0,
                "avg_energy": 0, "is_tonal": False}

    energies = [e for _, e in bands]
    avg_energy = np.mean(energies)
    max_idx = np.argmax(energies)
    dominant_freq = bands[max_idx][0]
    dominant_energy = bands[max_idx][1]

    # "tonal" means one band clearly dominates over background
    # filters out broadband noise like fans, typing, etc.
    is_tonal = dominant_energy > (avg_energy * DOMINANCE_RATIO) if avg_energy > 0 else False

    return {
        "bands": bands,
        "dominant_freq": dominant_freq,
        "dominant_energy": dominant_energy,
        "avg_energy": avg_energy,
        "is_tonal": is_tonal,
    }


def is_fsk_pattern(history):
    # check if recent chunks show the FSK alternating frequency pattern
    # FSK = two frequencies switching back and forth regularly
    # music/ringtones tend to stay on one frequency or sweep, not alternate cleanly
    if len(history) < 8:
        return False

    recent = history[-8:]

    if not all(h["is_tonal"] for h in recent):
        return False

    dom_freqs = [h["dominant_freq"] for h in recent]
    unique_freqs = set(dom_freqs)

    if len(unique_freqs) != 2:
        return False

    # need at least 4 transitions in 8 chunks to count as alternating
    transitions = sum(1 for i in range(1, len(dom_freqs)) if dom_freqs[i] != dom_freqs[i-1])
    return transitions >= 4


def format_alert(history, score):
    recent = history[-8:]
    dom_freqs = sorted(set(h["dominant_freq"] for h in recent if h["is_tonal"]))
    now = datetime.now().strftime("%H:%M:%S")

    lines = [
        "",
        "  !!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!",
        f"  !!  ALERT - FSK COVERT CHANNEL DETECTED        !!",
        "  !!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!",
        f"  !!  Time      : {now}",
        f"  !!  Freq pair : {dom_freqs[0]:.0f} Hz / {dom_freqs[1]:.0f} Hz",
        f"  !!  Score     : {score}/{SCORE_MAX}",
        "  !!",
        "  !!  possible data exfiltration in progress",
        "  !!  recommend: mute speakers, investigate",
        "  !!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!",
        "",
    ]
    return "\n".join(lines)


def monitor(threshold, verbose):
    chunk_samples = int(SAMPLE_RATE * CHUNK_DURATION)

    print("=" * 55)
    print("  ACOUSTIC ANOMALY DETECTOR - DEFENDER")
    print("=" * 55)
    print(f"  [*] scan range    : {SCAN_RANGE_LOW}-{SCAN_RANGE_HIGH} hz")
    print(f"  [*] alert at      : {threshold} suspicion points")
    print(f"  [*] verbose       : {verbose}")
    print()
    print("  [>] monitoring... (ctrl+c to stop)")
    print()

    history = []
    suspicion_score = 0
    alert_active = False
    chunks_analyzed = 0

    try:
        while True:
            raw = sd.rec(chunk_samples, samplerate=SAMPLE_RATE,
                         channels=1, dtype="float64", blocking=True)
            chunk = raw.flatten()
            chunks_analyzed += 1

            result = analyze_chunk(chunk)
            history.append(result)
            if len(history) > 20:
                history = history[-20:]

            fsk_detected = is_fsk_pattern(history)

            if fsk_detected:
                suspicion_score = min(suspicion_score + SCORE_INCREMENT, SCORE_MAX)
            else:
                suspicion_score = max(suspicion_score - SCORE_DECAY, 0)

            if verbose:
                status = "TONAL" if result["is_tonal"] else "noise"
                fsk_flag = " <-- FSK!" if fsk_detected else ""
                print(
                    f"  [{chunks_analyzed:>5}] "
                    f"dom={result['dominant_freq']:>7.0f}hz  "
                    f"ratio={result['dominant_energy']/result['avg_energy'] if result['avg_energy'] > 0 else 0:>5.1f}x  "
                    f"{status}  score={suspicion_score}/{SCORE_MAX}{fsk_flag}"
                )

            if suspicion_score >= threshold and not alert_active:
                print(format_alert(history, suspicion_score))
                alert_active = True
            elif suspicion_score < threshold // 2 and alert_active:
                print(f"  [*] signal gone. standing down. (score={suspicion_score})")
                print()
                alert_active = False
            elif not verbose and chunks_analyzed % 50 == 0:
                now = datetime.now().strftime("%H:%M:%S")
                print(f"  [{now}] chunks={chunks_analyzed}  score={suspicion_score}/{SCORE_MAX}  "
                      f"status={'ALERT' if alert_active else 'clean'}")

    except KeyboardInterrupt:
        print()
        print(f"  [*] stopped after {chunks_analyzed} chunks")
        print("=" * 55)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="acoustic anomaly detector")
    parser.add_argument("--threshold", type=int, default=ALERT_THRESHOLD,
                        help=f"suspicion score to trigger alert (default: {ALERT_THRESHOLD})")
    parser.add_argument("--verbose", action="store_true",
                        help="show per-chunk FFT analysis")
    args = parser.parse_args()
    monitor(threshold=args.threshold, verbose=args.verbose)
