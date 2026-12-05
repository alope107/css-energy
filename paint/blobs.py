"""blobs.py — the binary files both paint builds write (build.py, selftest/build.py): blank PNGs, optionally carrying
a tEXt chunk, and dcz (Dictionary-Compressed Zstandard) bodies."""
import hashlib, struct, zlib
import zstandard


def chunk(t, d):
    return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)


def png(w, h=1, text=b""):
    """A black w x h RGB PNG; `text` goes in a tEXt chunk (keyword k), which changes its bytes but not its pixels."""
    raw = b"".join(b"\x00" + b"\x00\x00\x00" * w for _ in range(h))
    out = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
    if text:
        out += chunk(b"tEXt", b"k\x00" + text)
    return out + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


def dcz(dictionary, data):
    """A dcz body: the 8-byte magic, the dictionary's SHA-256, then data compressed with it as a raw-content dictionary."""
    zd = zstandard.ZstdCompressionDict(dictionary, dict_type=zstandard.DICT_TYPE_RAWCONTENT)
    return (b"\x5e\x2a\x4d\x18\x20\x00\x00\x00" + hashlib.sha256(dictionary).digest()
            + zstandard.ZstdCompressor(dict_data=zd).compress(data))
