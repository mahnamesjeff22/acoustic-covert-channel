# ecc_utils.py
# hamming(7,4) error correction - 4 data bits become 7 bits, can fix 1 flipped bit per block
# we needed this because background noise kept flipping bits


def hamming_encode_block(d1, d2, d3, d4):
    # encode 4 data bits into 7-bit hamming codeword
    # the 3 parity bits overlap in a way that lets us find any single-bit error later
    p1 = d1 ^ d2 ^ d4
    p2 = d1 ^ d3 ^ d4
    p3 = d2 ^ d3 ^ d4

    return [p1, p2, d1, p3, d2, d3, d4]


def hamming_decode_block(block):
    # decode a 7-bit block and correct single-bit errors
    # syndrome = recomputed parity checks; nonzero syndrome = error at that bit position
    p1, p2, d1, p3, d2, d3, d4 = block

    s1 = p1 ^ d1 ^ d2 ^ d4
    s2 = p2 ^ d1 ^ d3 ^ d4
    s3 = p3 ^ d2 ^ d3 ^ d4

    syndrome = s1 + s2 * 2 + s3 * 4
    corrected = False

    if syndrome != 0:
        error_pos = syndrome - 1   # syndrome gives 1-indexed position, convert to 0-indexed
        block[error_pos] ^= 1      # flip the bad bit back
        corrected = True

        p1, p2, d1, p3, d2, d3, d4 = block

    return [d1, d2, d3, d4], corrected


def hamming_encode(bits):
    # encode a full binary string with hamming(7,4)
    # pads input to multiple of 4, then encodes each nibble
    padding_needed = (4 - len(bits) % 4) % 4
    padded = bits + "0" * padding_needed

    encoded = ""
    for i in range(0, len(padded), 4):
        d1, d2, d3, d4 = [int(b) for b in padded[i:i+4]]
        block = hamming_encode_block(d1, d2, d3, d4)
        encoded += "".join(str(b) for b in block)

    return encoded


def hamming_decode(bits):
    # decode hamming-encoded binary string
    # processes 7 bits at a time, returns (decoded_bits, number_of_corrections)
    # correction count is useful for knowing how noisy the channel was
    corrections = 0
    decoded = ""

    num_blocks = len(bits) // 7
    for i in range(num_blocks):
        block = [int(b) for b in bits[i*7 : i*7 + 7]]
        data_bits, was_corrected = hamming_decode_block(block)
        if was_corrected:
            corrections += 1
        decoded += "".join(str(b) for b in data_bits)

    return decoded, corrections
