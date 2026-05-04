# benchmark.py
# runs a test transmission and measures how many bits/chars came through wrong
# logs to results.csv, run plot_results.py after to see charts

import os
import sys
import csv
import time
import argparse
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# fixed test string - both sides know this so we can compare without any out-of-band communication
# picked to cover uppercase, lowercase, digits, and symbols
TEST_PAYLOAD = "Test1234!@"

RESULTS_FILE = "results.csv"

CSV_HEADERS = [
    "timestamp", "distance_m", "noise_level", "freq_mode",
    "freq_low_hz", "freq_high_hz", "bit_duration_s",
    "ecc_enabled", "encryption_enabled",
    "expected_msg", "received_msg",
    "expected_bits", "received_bits",
    "total_bits", "bit_errors", "bit_error_rate",
    "char_errors", "char_error_rate",
    "hamming_corrections", "tx_time_s", "effective_bps",
]


def text_to_bits(text):
    return "".join(format(ord(c), "08b") for c in text)


def calculate_bit_error_rate(expected, received):
    # compare two binary strings bit by bit
    # missing bits count as errors, extra bits are ignored
    total = len(expected)
    errors = 0

    for i in range(total):
        if i >= len(received):
            errors += 1
        elif expected[i] != received[i]:
            errors += 1

    rate = errors / total if total > 0 else 0.0
    return total, errors, rate


def calculate_char_error_rate(expected, received):
    max_len = max(len(expected), len(received))
    if max_len == 0:
        return 0, 0.0

    errors = 0
    for i in range(max_len):
        e = expected[i] if i < len(expected) else ""
        r = received[i] if i < len(received) else ""
        if e != r:
            errors += 1

    rate = errors / len(expected) if len(expected) > 0 else 0.0
    return errors, rate


def ensure_csv_exists():
    if not os.path.exists(RESULTS_FILE):
        with open(RESULTS_FILE, "w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(CSV_HEADERS)


def log_result(row):
    ensure_csv_exists()
    with open(RESULTS_FILE, "a", newline="") as f:
        writer = csv.writer(f)
        writer.writerow([row.get(h, "") for h in CSV_HEADERS])


def run_transmit():
    from transmitter import transmit

    print("=" * 55)
    print("  BENCHMARK - TRANSMITTER")
    print("=" * 55)
    print(f"  [*] test payload: {TEST_PAYLOAD}")
    print(f"  [*] length: {len(TEST_PAYLOAD)} chars, {len(text_to_bits(TEST_PAYLOAD))} bits")
    print()
    print("  [>] make sure receiver is already listening!")
    print()
    time.sleep(1)

    start = time.time()
    transmit(TEST_PAYLOAD)
    elapsed = time.time() - start

    print()
    print(f"  [*] took {elapsed:.1f}s")
    print("  [*] check receiver for results")
    print("=" * 55)


def run_receive(distance, noise):
    from config import (
        SAMPLE_RATE, BIT_DURATION, LISTEN_DURATION,
        FREQ_LOW, FREQ_HIGH, FREQ_BANDWIDTH,
        PREAMBLE, USE_ENCRYPTION, AES_KEY,
        ERROR_CORRECT
    )
    import numpy as np
    import sounddevice as sd
    from receiver import detect_bit, find_preamble, bits_to_text, decode_from_offset

    if ERROR_CORRECT:
        from ecc_utils import hamming_decode
    if USE_ENCRYPTION:
        from crypto_utils import decrypt

    samples_per_bit = int(SAMPLE_RATE * BIT_DURATION)

    # figure out what freq range we're using
    if FREQ_LOW >= 15000:
        freq_mode = "ultrasonic"
    elif FREQ_LOW >= 10000:
        freq_mode = "near-ultrasonic"
    else:
        freq_mode = "audible"

    print("=" * 55)
    print("  BENCHMARK - RECEIVER")
    print("=" * 55)
    print(f"  [*] distance    : {distance}m")
    print(f"  [*] noise       : {noise}")
    print(f"  [*] freq mode   : {freq_mode} ({FREQ_LOW}/{FREQ_HIGH} hz)")
    print(f"  [*] ecc         : {'hamming(7,4)' if ERROR_CORRECT else 'off'}")
    print(f"  [*] encryption  : {'aes-256' if USE_ENCRYPTION else 'off'}")
    print(f"  [*] expecting   : {TEST_PAYLOAD}")
    print()
    print(f"  [>] listening for {LISTEN_DURATION}s...")
    print()

    start_time = time.time()
    raw = sd.rec(
        int(LISTEN_DURATION * SAMPLE_RATE),
        samplerate=SAMPLE_RATE,
        channels=1,
        dtype="float64"
    )
    sd.wait()
    audio = raw.flatten()

    print("  [*] recording done. decoding...")

    step = samples_per_bit // 8
    best_bits = None
    best_offset = -1
    corrections = 0

    for offset in range(0, samples_per_bit, step):
        bits = decode_from_offset(audio, offset)
        if find_preamble(bits) != -1:
            best_bits = bits
            best_offset = offset
            break

    if best_bits is None:
        print("  [-] no preamble found!")
        received_msg = ""
    else:
        data_start = find_preamble(best_bits)
        data_bits = best_bits[data_start:]

        if ERROR_CORRECT:
            data_bits, corrections = hamming_decode(data_bits)
            print(f"  [*] hamming corrections: {corrections}")

        received_msg = bits_to_text(data_bits)

        if USE_ENCRYPTION:
            try:
                received_msg = decrypt(received_msg, AES_KEY)
                print(f"  [+] decryption: ok")
            except Exception as e:
                print(f"  [!] decryption failed: {e}")
                received_msg = f"DECRYPT_FAIL:{received_msg[:20]}"

    # calculate metrics
    expected_bits = text_to_bits(TEST_PAYLOAD)
    received_bits = text_to_bits(received_msg) if received_msg else ""

    total_bits, bit_errors, ber = calculate_bit_error_rate(expected_bits, received_bits)
    char_errors, cer = calculate_char_error_rate(TEST_PAYLOAD, received_msg)

    payload_bits = len(expected_bits)
    tx_time = payload_bits * BIT_DURATION
    effective_bps = payload_bits / tx_time if tx_time > 0 else 0

    print()
    print("  +-------------- RESULTS ---------------+")
    print(f"  | expected : {TEST_PAYLOAD:<29}|")
    print(f"  | received : {received_msg:<29}|")
    print(f"  | BER      : {ber:.4f} ({bit_errors}/{total_bits} bits)       |")
    print(f"  | CER      : {cer:.4f} ({char_errors}/{len(TEST_PAYLOAD)} chars)      |")
    print(f"  | ECC fixes: {corrections:<29}|")
    print("  +---------------------------------------+")
    print()

    row = {
        "timestamp":            datetime.now().isoformat(),
        "distance_m":           distance,
        "noise_level":          noise,
        "freq_mode":            freq_mode,
        "freq_low_hz":          FREQ_LOW,
        "freq_high_hz":         FREQ_HIGH,
        "bit_duration_s":       BIT_DURATION,
        "ecc_enabled":          ERROR_CORRECT,
        "encryption_enabled":   USE_ENCRYPTION,
        "expected_msg":         TEST_PAYLOAD,
        "received_msg":         received_msg,
        "expected_bits":        expected_bits,
        "received_bits":        received_bits,
        "total_bits":           total_bits,
        "bit_errors":           bit_errors,
        "bit_error_rate":       round(ber, 6),
        "char_errors":          char_errors,
        "char_error_rate":      round(cer, 6),
        "hamming_corrections":  corrections,
        "tx_time_s":            round(tx_time, 2),
        "effective_bps":        round(effective_bps, 2),
    }

    log_result(row)
    print(f"  [+] saved to {RESULTS_FILE}")
    print("  run more trials then: python plot_results.py")
    print("=" * 55)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="benchmark the acoustic covert channel")
    subparsers = parser.add_subparsers(dest="mode")

    tx_parser = subparsers.add_parser("transmit", help="send test payload")

    rx_parser = subparsers.add_parser("receive", help="listen and measure")
    rx_parser.add_argument("--distance", type=float, required=True,
                           help="distance between devices in meters (e.g. 0.5, 1.0, 2.0)")
    rx_parser.add_argument("--noise", type=str, default="quiet",
                           choices=["quiet", "moderate", "loud"],
                           help="ambient noise level (your best guess)")

    args = parser.parse_args()

    if args.mode == "transmit":
        run_transmit()
    elif args.mode == "receive":
        run_receive(args.distance, args.noise)
    else:
        parser.print_help()
