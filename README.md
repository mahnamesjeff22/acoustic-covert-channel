# acoustic covert channel — airgap exfiltration demo

so basically this sends secret data between two computers using sound. no wifi, no usb, nothing like that.
we encode the data as audio tones (FSK), play it through the speaker, and decode it on the other side with a mic.

turns out this is a real attack vector that researchers at ben-gurion uni have published on.
we built our own version from scratch for our cybersecurity final project.

no network. no usb. no bluetooth. just sound.

---

## what it does

```
[air-gapped machine]                     [attacker's device]
  secret.txt: "KEY_42"                     mic recording
       |                                        |
  text -> bits -> AES encrypt         audio -> FFT -> bits
       |                                        |
  bit 0 = 1000 Hz tone   )))))))    -> AES decrypt -> "KEY_42"
  bit 1 = 2000 Hz tone   )))))))
       |
  hamming ECC added for error tolerance
```

transmission speed: ~10 bps (slow but stealthy)
range tested: up to ~2 meters reliably

---

## features

- **FSK encoding** — bit 0 = 1000 Hz, bit 1 = 2000 Hz, 100ms per bit
- **AES-256-CBC encryption** — payload encrypted before transmission, random IV each time
- **hamming(7,4) ECC** — error correction that survives background noise
- **preamble sync** — `10101010` header so receiver can find the start of a frame
- **sliding window decoder** — handles timing drift between transmitter and receiver
- **dropper** — simulates a malware dropper: persists itself, harvests a secret, exfiltrates it
- **defender** — real-time IDS that listens for FSK patterns and alerts if it detects them
- **benchmarking** — measures bit error rate, char error rate, and ECC corrections at different distances

---

## setup

```bash
pip install numpy sounddevice scipy cryptography
```

both machines need the same `config.py` — especially `AES_KEY`, `FREQ_LOW`, `FREQ_HIGH`, `BIT_DURATION`.

---

## usage

### basic demo (two laptops)

```bash
# laptop 1 (receiver / attacker device) — run this first
python receiver.py

# laptop 2 (transmitter / air-gapped target) — run after receiver is listening
python transmitter.py "SECRET_KEY_42"
```

### full attack chain demo

```bash
# on the target machine — simulates malware dropping, harvesting, and exfiltrating
python dropper.py
```

reads from `demo_secret.txt` (or falls back to hostname:username), encrypts it, transmits via audio.

### single machine test

open two terminals:

```bash
# terminal 1
python receiver.py

# terminal 2
python transmitter.py "hello world"
```

### defender / IDS

```bash
# run on the machine you want to protect
python defender.py

# more sensitive
python defender.py --threshold 6

# see per-chunk FFT breakdown
python defender.py --verbose
```

---

## benchmarking

```bash
# receiver machine — run this first, then immediately run transmit on the other laptop
python benchmark.py receive --distance 0.5 --noise quiet

# transmitter machine
python benchmark.py transmit

# after collecting runs at different distances, generate charts
python plot_results.py
```

tip: turn off encryption in `config.py` (`USE_ENCRYPTION = False`) when benchmarking
so transmission is faster (~15s instead of ~60s).

repeat at different distances (0.25m, 0.5m, 1m, 1.5m, 2m) and flip `ERROR_CORRECT`
on/off to get the full comparison dataset.

---

## config

everything lives in `config.py`:

| setting | default | what it does |
|---|---|---|
| `SAMPLE_RATE` | 44100 | audio sample rate (hz) |
| `BIT_DURATION` | 0.1 | seconds per bit (lower = faster but more errors) |
| `FREQ_LOW` | 1000 | frequency for bit 0 (hz) |
| `FREQ_HIGH` | 2000 | frequency for bit 1 (hz) |
| `USE_ENCRYPTION` | True | AES-256-CBC encrypt before transmit |
| `ERROR_CORRECT` | True | hamming(7,4) ECC |
| `LISTEN_DURATION` | 30 | how long receiver records (seconds) |

to test near-ultrasonic: set `FREQ_LOW=14000`, `FREQ_HIGH=15000`.
humans can't hear it, but most laptop mics/speakers can still handle it.

---

## troubleshooting

| symptom | fix |
|---|---|
| `ModuleNotFoundError` | `pip install numpy sounddevice scipy cryptography` |
| no preamble detected | turn up speaker volume, get closer |
| garbled output | make sure config.py is identical on both machines |
| transmit takes 60+ seconds | set `USE_ENCRYPTION = False` for testing |
| receiver times out | increase `LISTEN_DURATION` in config.py |
| defender false positives | increase `--threshold` (default 10) |

---

## file structure

```
.
├── config.py          <- all tunable parameters, edit this first
├── transmitter.py     <- FSK encoder, AES encrypt, audio playback
├── receiver.py        <- mic recording, FFT decoder, AES decrypt
├── crypto_utils.py    <- AES-256-CBC encrypt/decrypt helpers
├── ecc_utils.py       <- hamming(7,4) encode/decode + syndrome correction
├── dropper.py         <- simulated malware: persist -> harvest -> exfiltrate
├── defender.py        <- real-time IDS, detects FSK patterns in mic audio
├── benchmark.py       <- measure BER/CER at different distances, logs to CSV
├── plot_results.py    <- generates charts from benchmark results
├── demo_secret.txt    <- sample payload for dropper demo
└── results.csv        <- benchmark output (generated when you run benchmark.py)
```

---

## how the ECC works

hamming(7,4) takes 4 data bits and encodes them as 7 bits with 3 parity bits.
on the receiver side, syndrome decoding can detect and correct any single-bit error per 7-bit block.

```
4 data bits  ->  7 encoded bits  ->  transmit  ->  correct 1-bit errors  ->  4 data bits
```

effectively adds ~75% overhead but makes the channel much more reliable in noisy environments.

---

## how the defender works

1. records mic audio in 100ms chunks
2. runs FFT on each chunk, finds which frequency band dominates
3. checks if the last 8 chunks show two frequencies alternating (FSK signature)
4. maintains a suspicion score: +2 per suspicious chunk, -1 per clean chunk
5. fires an alert when score crosses threshold (default: 10)

distinguishes FSK from normal sounds by checking that one band dominates with 3x the average energy across all bands (so background hiss doesn't trigger it).

---

## academic references

1. Guri, M. et al. *MOSQUITO: Covert Ultrasonic Transmissions between Two Air-Gapped Computers using Speaker-to-Speaker Communication.* IEEE CNS 2018.
2. Guri, M. et al. *AirHopper: Bridging the Air-Gap between Isolated Networks and Mobile Phones using Radio Frequencies.* IEEE MALWARE 2014.
3. Guri, M. *POWER-SUPPLaY: Leaking Data from Air-Gapped Systems by Observation of Power Supplies.* arXiv 2020.
4. Shannon, C.E. *A Mathematical Theory of Communication.* Bell System Technical Journal, 1948.
