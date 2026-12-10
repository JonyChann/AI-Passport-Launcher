"""Scan an image for embedded ESP application images and filesystems."""
import struct
import sys

APP_DESC_MAGIC = 0xABCD5432


def image_len(blob):
    if len(blob) < 24 or blob[0] != 0xE9:
        return None
    nseg = blob[1]
    ext = struct.unpack_from("<H", blob, 12)[0] != 0xFFFF
    pos = 24 if ext else 8
    for _ in range(nseg):
        if pos + 8 > len(blob):
            return None
        _, ln = struct.unpack_from("<II", blob, pos)
        pos += 8 + (ln + 3) // 4 * 4
    pos = (pos + 1 + 15) // 16 * 16
    if blob[23] == 1:
        pos += 32
    return pos


def scan(path):
    data = open(path, "rb").read()
    print(f"{path} ({len(data):,} bytes)")
    step = 0x1000
    found = []
    for off in range(0, len(data) - 0x100, step):
        if data[off] != 0xE9:
            continue
        desc = data[off + 0x20: off + 0x20 + 4]
        if len(desc) < 4 or struct.unpack("<I", desc)[0] != APP_DESC_MAGIC:
            continue
        ln = image_len(data[off:])
        proj = data[off + 0x40: off + 0x60].split(b"\x00", 1)[0].decode("utf-8", "replace")
        ver = data[off + 0x30: off + 0x50].split(b"\x00", 1)[0].decode("utf-8", "replace")
        date = data[off + 0x70: off + 0x80].split(b"\x00", 1)[0].decode("utf-8", "replace")
        tm = data[off + 0x60: off + 0x70].split(b"\x00", 1)[0].decode("utf-8", "replace")
        found.append((off, ln, proj, ver, date, tm))
        print(f"  0x{off:08x} app image  len={ln}  {proj} {ver}  {date} {tm}")
    # filesystem signatures
    for name, magic in (("esp_littlefs", b"littlefs"), ("spiffs", b"\x29\x05\x14\x20")):
        idx = data.find(magic)
        hits = []
        while idx != -1 and len(hits) < 6:
            hits.append(idx)
            idx = data.find(magic, idx + 1)
        if hits:
            print(f"  {name} markers at: " + ", ".join(f"0x{h:x}" for h in hits))
    fat = data.find(b"\x55\xaa", 0x1fe)
    if fat != -1:
        print(f"  possible FAT boot sector at 0x{fat - 0x1fe:x}")
    if not found:
        print("  no embedded app images found")


if __name__ == "__main__":
    scan(sys.argv[1])
