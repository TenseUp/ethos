"""Perceptual image hashing (pHash via DCT) for detecting reused product photos.

Clone listings on Temu/AliExpress overwhelmingly reuse the exact same
manufacturer product photography — this catches that even when the images
are re-compressed, resized, or lightly watermarked, which byte-identical
hashing (md5/sha) would miss entirely.

Implemented from scratch on top of Pillow + a manual DCT, no imagehash
dependency, so the matching pipeline doesn't inherit an extra unmaintained
transitive dependency for something this small.
"""

from __future__ import annotations

import math

from PIL import Image

_HASH_SIZE = 8
_IMAGE_SIZE = 32  # downscale before DCT, standard pHash approach


def _dct_1d(vector: list[float]) -> list[float]:
    n = len(vector)
    result = [0.0] * n
    factor = math.pi / (2 * n)
    for k in range(n):
        total = 0.0
        for i in range(n):
            total += vector[i] * math.cos((2 * i + 1) * k * factor)
        result[k] = total * (math.sqrt(1 / n) if k == 0 else math.sqrt(2 / n))
    return result


def _dct_2d(matrix: list[list[float]]) -> list[list[float]]:
    # DCT applied to rows, then columns.
    rows = [_dct_1d(row) for row in matrix]
    cols = list(zip(*rows))
    cols_transformed = [_dct_1d(list(col)) for col in cols]
    return [list(row) for row in zip(*cols_transformed)]


def phash(image_bytes: bytes) -> int:
    """Returns a 64-bit perceptual hash as an int."""
    with Image.open(__import__("io").BytesIO(image_bytes)) as img:
        img = img.convert("L").resize((_IMAGE_SIZE, _IMAGE_SIZE), Image.LANCZOS)
        pixels = [[img.getpixel((x, y)) for x in range(_IMAGE_SIZE)] for y in range(_IMAGE_SIZE)]

    dct = _dct_2d(pixels)
    # Keep the top-left low-frequency block (excluding the DC term at [0][0]
    # which just encodes average brightness, not structure).
    low_freq = [dct[y][x] for y in range(_HASH_SIZE) for x in range(_HASH_SIZE)]
    dc_excluded = low_freq[1:]
    avg = sum(dc_excluded) / len(dc_excluded)

    bits = 0
    for i, val in enumerate(low_freq):
        bits <<= 1
        if val > avg:
            bits |= 1
    return bits


def hamming_distance(hash_a: int, hash_b: int) -> int:
    return bin(hash_a ^ hash_b).count("1")


def images_match(hash_a: int, hash_b: int, max_distance: int = 6) -> bool:
    """max_distance=6 out of 64 bits is a conservative threshold (~90%+ similarity)
    tuned to tolerate re-compression/resizing while still rejecting genuinely
    different product photos.
    """
    return hamming_distance(hash_a, hash_b) <= max_distance
