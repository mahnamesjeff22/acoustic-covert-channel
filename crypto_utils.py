# crypto_utils.py
# AES-256 encrypt/decrypt - wraps the cryptography library
# random IV each time so the same message looks different

import os
import base64

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives import padding as sym_padding


def encrypt(plaintext, key):
    # generate random IV, pad plaintext to AES block size, encrypt, prepend IV, base64 encode
    # base64 output means no null bytes - important since we use null as our end marker
    iv = os.urandom(16)

    padder = sym_padding.PKCS7(128).padder()
    padded_data = padder.update(plaintext.encode("utf-8")) + padder.finalize()

    cipher = Cipher(algorithms.AES(key), modes.CBC(iv))
    encryptor = cipher.encryptor()
    ciphertext = encryptor.update(padded_data) + encryptor.finalize()

    # pack as base64(IV + ciphertext) - receiver needs the IV to decrypt
    token = base64.b64encode(iv + ciphertext).decode("ascii")
    return token


def decrypt(token, key):
    # reverse of encrypt - decode base64, split IV from ciphertext, decrypt, remove padding
    raw = base64.b64decode(token)

    iv = raw[:16]
    ciphertext = raw[16:]

    cipher = Cipher(algorithms.AES(key), modes.CBC(iv))
    decryptor = cipher.decryptor()
    padded_data = decryptor.update(ciphertext) + decryptor.finalize()

    unpadder = sym_padding.PKCS7(128).unpadder()
    plaintext = unpadder.update(padded_data) + unpadder.finalize()

    return plaintext.decode("utf-8")
