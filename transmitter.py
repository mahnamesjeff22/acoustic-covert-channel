# transmitter.py
# plays tones through the speaker to send data
# run this on the machine youre exfiltrating from

import sys
import time
import numpy as np
import sounddevice as sd

from config import (
    SAMPLE_RATE, BIT_DURATION, AMPLITUDE,
    FREQ_LOW, FREQ_HIGH,
    PREAMBLE, END_MARKER,
    USE_ENCRYPTION, AES_KEY,
    ERROR_CORRECT
)

if USE_ENCRYPTION:
    from crypto_utils import encrypt
if ERROR_CORRECT:
    from ecc_utils import hamming_encode


def generate_tone(freq, duration):
    # generate a sine wave at the given frequency
    # apply a short fade in/out (5ms) at the edges to stop clicking sounds at bit boundaries
    n_samples = int(SAMPLE_RATE * duration)
    t = np.linspace(0, duration, n_samples, endpoint=False)
    tone = AMPLITUDE * np.sin(2 * np.pi * freq * t)

    # fade removes the click - without this it sounds pretty bad
    fade_len = int(SAMPLE_RATE * 0.005)
    tone[:fade_len]  *= np.linspace(0, 1, fade_len)
    tone[-fade_len:] *= np.linspace(1, 0, fade_len)

    return tone


def text_to_bits(text):
    # each character -> 8 bits (standard ASCII encoding)
    # e.g. 'A' -> '01000001'
    return "".join(format(ord(char), "08b") for char in text)


def build_frame(message):
    # wrap the message bits with preamble so receiver knows when data starts
    # null byte at the end tells receiver to stop reading
    payload_bits = text_to_bits(message) + text_to_bits("\x00")

    if ERROR_CORRECT:
        payload_bits = hamming_encode(payload_bits)

    frame = PREAMBLE + payload_bits
    return frame


def transmit(message):
    print("=" * 50)
    print("  ACOUSTIC COVERT CHANNEL - TRANSMITTER")
    print("=" * 50)
    print(f"  [*] secret payload : {message}")

    if USE_ENCRYPTION:
        message = encrypt(message, AES_KEY)
        print(f"  [*] encrypted (aes): {message[:40]}...")
    else:
        print("  [*] encryption off (plaintext)")

    frame = build_frame(message)
    total_bits = len(frame)
    duration_s = total_bits * BIT_DURATION

    print(f"  [*] frame bits  : {total_bits}  (incl. preamble)")
    print(f"  [*] freqs       : {FREQ_LOW}hz (0) / {FREQ_HIGH}hz (1)")
    print(f"  [*] est. time   : {duration_s:.1f}s")
    print()

    # build full audio signal - one tone per bit, then concatenate
    audio_chunks = []
    for bit in frame:
        freq = FREQ_HIGH if bit == "1" else FREQ_LOW
        audio_chunks.append(generate_tone(freq, BIT_DURATION))

    audio = np.concatenate(audio_chunks)

    print("  [>] transmitting now - make sure receiver is running...")
    time.sleep(0.5)  # small pause so receiver has time to settle

    sd.play(audio, SAMPLE_RATE)
    sd.wait()

    print()
    print("  [+] done.")
    print("=" * 50)


if __name__ == "__main__":
    secret = sys.argv[1] if len(sys.argv) > 1 else "SECRET_KEY_42"
    transmit(secret)
