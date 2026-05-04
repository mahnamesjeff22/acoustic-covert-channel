# config.py - shared settings for the whole project
# both transmitter and receiver import from here, change once and it applies to both sides

# audio stuff
SAMPLE_RATE     = 44100       # standard sample rate, works on basically everything
BIT_DURATION    = 0.1         # 100ms per bit = 10 bits/sec (slow but way more reliable)
AMPLITUDE       = 0.5         # 0.5 keeps it below clipping

# FSK frequencies - 0 bit = low freq, 1 bit = high freq
# gap between them needs to be big enough that the FFT can actually tell them apart
FREQ_LOW        = 1000        # Hz
FREQ_HIGH       = 2000        # Hz
FREQ_BANDWIDTH  = 150         # how wide of a window we check around each freq

# preamble = tells the receiver "hey data is starting now"
# alternating bits make a pretty obvious FFT signature
PREAMBLE        = "10101010"
END_MARKER      = "00000000"  # null byte signals end of message

LISTEN_DURATION = 70        # seconds the receiver records before giving up

# AES-256-CBC encryption
# both sides need the same key - in real malware this would be hardcoded into the dropper
USE_ENCRYPTION  = True
AES_KEY         = bytes.fromhex(
    "4f8a1b3c9d2e5f7a0b6c8d4e1f3a5b7c"
    "9d0e2f4a6b8c1d3e5f7a0b2c4d6e8f1a"
)

# hamming(7,4) error correction
# 1.75x more bits to transmit but can fix single-bit errors from background noise
ERROR_CORRECT   = True

# future idea - shift to ultrasonic range so humans cant even hear it
# ULTRASONIC_LOW  = 18000
# ULTRASONIC_HIGH = 19000
