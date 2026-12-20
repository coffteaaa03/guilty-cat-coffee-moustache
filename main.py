#!/usr/bin/env python3
"""Entry program for make.fun's "Caught Red-Handed: The Guilty Cat".

The joke is a denial that the picture itself refutes. A plump orange
tabby sits on a desk next to a red mug it has just knocked over; coffee
is still pouring across a stack of banknotes. The cat sports a dark
coffee moustache, drips hang from its chin, one soaked paw is raised
in a "wait, hear me out" gesture, and its flattened ears and sideways
glare scream guilt while the owner's finger jabs in from the right
edge of the frame. Underneath, the caption insists: "I don't even
drink coffee."

That gag only works if every piece of evidence reads instantly, even
shrunk to a thumbnail, so the artwork travels with the repository as
entry.png (1024x1024) instead of being redrawn procedurally at run
time. This script's job is narrower and stricter: prove the shipped
file really is one complete PNG at the exact gate dimensions and
under the 1 MiB cap, then copy those verified bytes, unchanged, to
/output/entry.png. What the judge opens is therefore bit-for-bit the
image that was inspected locally at full size and at 128px.

Standard library only; no network access and no credentials.
"""

import hashlib
import os
import zlib
from pathlib import Path

# Every PNG stream opens with these eight bytes.
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"

REPO_DIR = Path(__file__).resolve().parent
PICTURE = REPO_DIR / "entry.png"
DESTINATION = Path(os.environ.get("ENTRY_OUT", "/output/entry.png"))

SIZE_CAP = 1024 * 1024          # gate: the file may not exceed 1 MiB
WANTED_WIDTH = 1024             # gate: exactly 1024 pixels wide
WANTED_HEIGHT = 1024            # gate: exactly 1024 pixels tall


def fail(reason):
    """Abort with a plain explanation of which gate check broke."""
    raise SystemExit("entry.png rejected: " + reason)


def read_picture(path):
    """Load the asset, refusing anything already over the size cap."""
    blob = path.read_bytes()
    if len(blob) > SIZE_CAP:
        fail(f"{len(blob)} bytes is over the 1 MiB limit")
    if not blob.startswith(PNG_MAGIC):
        fail("missing PNG signature")
    return blob


def walk_chunks(blob):
    """Yield (chunk_type, chunk_payload) pairs, checking every CRC.

    A PNG is a chain of chunks, each laid out as a 4-byte big-endian
    length, a 4-byte type tag, the payload, and a 4-byte CRC covering
    the tag plus payload. Walking the whole chain (rather than
    trusting the header alone) is what proves the file is whole:
    a truncated or corrupted asset fails here instead of at judging.
    """
    cursor = len(PNG_MAGIC)
    total = len(blob)
    while cursor < total:
        if cursor + 8 > total:
            fail("chunk header runs past the end of the file")
        length = int.from_bytes(blob[cursor:cursor + 4], "big")
        tag = blob[cursor + 4:cursor + 8]
        payload_start = cursor + 8
        payload_end = payload_start + length
        crc_end = payload_end + 4
        if crc_end > total:
            fail(f"chunk {tag!r} is truncated")
        payload = blob[payload_start:payload_end]
        stored_crc = int.from_bytes(blob[payload_end:crc_end], "big")
        computed_crc = zlib.crc32(tag + payload) & 0xFFFFFFFF
        if stored_crc != computed_crc:
            fail(f"CRC mismatch in chunk {tag!r}")
        yield tag, payload, crc_end
        cursor = crc_end


def verify_picture(blob):
    """Confirm IHDR dimensions, a closing IEND, and no trailing junk."""
    first = True
    finished_at = None
    for tag, payload, chunk_end in walk_chunks(blob):
        if first:
            # The header chunk must come first and carries the size.
            if tag != b"IHDR":
                fail("first chunk is not IHDR")
            width = int.from_bytes(payload[0:4], "big")
            height = int.from_bytes(payload[4:8], "big")
            if (width, height) != (WANTED_WIDTH, WANTED_HEIGHT):
                fail(f"dimensions are {width}x{height}, gate wants "
                     f"{WANTED_WIDTH}x{WANTED_HEIGHT}")
            first = False
        if tag == b"IEND":
            finished_at = chunk_end
            break
    if finished_at is None:
        fail("no IEND chunk, so the PNG is not complete")
    if finished_at != len(blob):
        fail("extra bytes trail after IEND")
    return blob


def main():
    verified = verify_picture(read_picture(PICTURE))
    DESTINATION.parent.mkdir(parents=True, exist_ok=True)
    DESTINATION.write_bytes(verified)
    print(f"wrote {DESTINATION}: {len(verified)} bytes, "
          f"{WANTED_WIDTH}x{WANTED_HEIGHT} PNG, "
          f"sha256 {hashlib.sha256(verified).hexdigest()}")


if __name__ == "__main__":
    main()
