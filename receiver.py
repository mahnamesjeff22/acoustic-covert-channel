# receiver.py
# listens on the mic and decodes whatever the transmitter sent

import numpy as np
import sounddevice as sd
from scipy.signal import butter, sosfilt

from config import (
    SAMPLE_RATE, BIT_DURATION, LISTEN_DURATION,
    FREQ_LOW, FREQ_HIGH, FREQ_BANDWIDTH,
    PREAMBLE,
    USE_ENCRYPTION, AES_KEY,
    ERROR_CORRECT
)

if USE_ENCRYPTION:
    from crypto_utils import decrypt
if ERROR_CORRECT:
    from ecc_utils import hamming_decode


def bandpass_filter(audio, low, high):
    # butterworth bandpass filter to cut out noise outside our target freq range
    nyq = SAMPLE_RATE / 2
    sos = butter(5, [low / nyq, high / nyq], btype="band", output="sos")
    return sosfilt(sos, audio)


def detect_bit(chunk):
    # run FFT on a chunk of audio, compare energy at FREQ_LOW vs FREQ_HIGH
    # whichever has more energy = that's the bit value
    fft_mag = np.abs(np.fft.rfft(chunk))
    freqs   = np.fft.rfftfreq(len(chunk), d=1.0 / SAMPLE_RATE)

    def energy_at(target_freq):
        mask = (freqs >= target_freq - FREQ_BANDWIDTH) & \
               (freqs <= target_freq + FREQ_BANDWIDTH)
        return np.sum(fft_mag[mask])

    e_low  = energy_at(FREQ_LOW)
    e_high = energy_at(FREQ_HIGH)

    return "1" if e_high > e_low else "0"


def bits_to_text(bits):
    # convert binary string back to text, stop reading at null byte
    text = ""
    for i in range(0, len(bits) - 7, 8):
        byte_str = bits[i : i + 8]
        char_code = int(byte_str, 2)
        if char_code == 0:  # null terminator
            break
        try:
            text += chr(char_code)
        except ValueError:
            text += "?"  # mark unprintable bytes
    return text


def find_preamble(bits):
    # scan bit stream for the preamble pattern
    # returns index right after preamble (= start of actual data), or -1 if not found
    idx = bits.find(PREAMBLE)
    if idx == -1:
        return -1
    return idx + len(PREAMBLE)


def decode_from_offset(audio, offset_samples):
    # decode bits starting from a given sample offset
    # we try multiple offsets to handle timing misalignment between tx and rx
    samples_per_bit = int(SAMPLE_RATE * BIT_DURATION)
    bits = ""
    for i in range(offset_samples, len(audio) - samples_per_bit, samples_per_bit):
        chunk = audio[i : i + samples_per_bit]
        bits += detect_bit(chunk)
    return bits


def receive():
    samples_per_bit = int(SAMPLE_RATE * BIT_DURATION)

    print("=" * 50)
    print("  ACOUSTIC COVERT CHANNEL - RECEIVER")
    print("=" * 50)
    print(f"  [*] listening for {LISTEN_DURATION}s on default mic...")
    print(f"  [*] looking for FSK: {FREQ_LOW}hz / {FREQ_HIGH}hz")
    print()
    print("  [>] start the transmitter now on the target machine")
    print()

    raw = sd.rec(
        int(LISTEN_DURATION * SAMPLE_RATE),
        samplerate=SAMPLE_RATE,
        channels=1,
        dtype="float64"
    )
    sd.wait()
    audio = raw.flatten()

    print("  [*] recording done. scanning for preamble...")

    # try 8 different starting offsets within one bit window
    # this handles the case where transmission started mid-chunk
    step = samples_per_bit // 8
    best_bits = None
    best_offset = -1

    for offset in range(0, samples_per_bit, step):
        bits = decode_from_offset(audio, offset)
        if find_preamble(bits) != -1:
            best_bits = bits
            best_offset = offset
            break

    if best_bits is None:
        total_bits = len(decode_from_offset(audio, 0))
        print(f"  [*] bits scanned: {total_bits}")
        print()
        print("  [-] no preamble found. things to try:")
        print("       - turn up speaker volume on transmitting machine")
        print("       - move devices closer together")
        print("       - make sure config.py is the same on both machines")
        print("=" * 50)
        return None

    data_start = find_preamble(best_bits)
    print(f"  [+] preamble found! (offset {best_offset} samples, bit {data_start})")

    data_bits = best_bits[data_start:]

    if ERROR_CORRECT:
        data_bits, corrections = hamming_decode(data_bits)
        print(f"  [*] hamming: corrected {corrections} error(s)")

    message = bits_to_text(data_bits)

    if USE_ENCRYPTION:
        print(f"  [*] ciphertext: {message[:40]}...")
        try:
            message = decrypt(message, AES_KEY)
            print(f"  [+] aes decryption: ok")
        except Exception as e:
            print(f"  [!] decryption failed: {e}")

    print()
    print("  +---------------------------------+")
    print(f"  |  DECODED SECRET: {message:<17}|")
    print("  +---------------------------------+")
    print()
    print("=" * 50)

    return message


if __name__ == "__main__":
    receive()
