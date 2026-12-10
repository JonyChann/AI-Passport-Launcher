"""Extract the software partitions from a full-flash ESP image.

Parses the partition table at 0x8000, cuts every partition into its own
file, trims the app partition to the real ESP application image length
(header + segments + checksum/padding + optional append hash) and verifies
the XOR checksum and the appended SHA-256.

Usage:
  python tools/extract_software.py <full.bin> <outdir>
"""
import hashlib
import json
import os
import struct
import sys

PT_MAGIC = b"\xaa\x50"
APP_DESC_MAGIC = 0xABCD5432
IMG_MAGIC = 0xE9
TYPES = {0: "app", 1: "data"}
APP_SUB = {0x00: "factory", 0x10: "ota_0", 0x11: "ota_1", 0x20: "test"}
DATA_SUB = {0x00: "ota", 0x01: "phy", 0x02: "nvs", 0x03: "coredump",
            0x04: "nvs_keys", 0x05: "efuse", 0x06: "undefined",
            0x80: "esphttpd", 0x81: "fat", 0x82: "spiffs", 0x83: "littlefs"}


def align(v, n):
    return (v + n - 1) // n * n


def read_table(data, off):
    out = []
    for i in range(95):
        rec = data[off + i * 32: off + (i + 1) * 32]
        if len(rec) < 32 or rec[:2] != PT_MAGIC:
            break
        ptype, sub, addr, size = struct.unpack_from("<BBII", rec, 2)
        label = rec[12:28].split(b"\x00", 1)[0].decode("utf-8", "replace")
        out.append({"index": i, "label": label, "ptype": ptype, "sub": sub,
                    "offset": addr, "size": size})
    return out


def parse_image(blob):
    """Return (length, info) for an ESP application image."""
    if len(blob) < 24 or blob[0] != IMG_MAGIC:
        return None, None
    nseg = blob[1]
    entry = struct.unpack_from("<I", blob, 4)[0]
    ext = struct.unpack_from("<H", blob, 12)[0] != 0xFFFF
    pos = 24 if ext else 8
    segs, xor = [], 0xEF
    for _ in range(nseg):
        if pos + 8 > len(blob):
            return None, None
        addr, ln = struct.unpack_from("<II", blob, pos)
        pos += 8
        payload = blob[pos:pos + ln]
        if len(payload) != ln:
            return None, None
        for b in payload:
            xor ^= b
        segs.append({"addr": addr, "len": ln})
        pos += align(ln, 4)
    if pos >= len(blob):
        return None, None
    csum = blob[pos]
    pos = align(pos + 1, 16)
    hash_appended = blob[23] == 1
    sha_ok = None
    if hash_appended and len(blob) >= pos + 32:
        calc = hashlib.sha256(blob[:pos]).digest()
        sha_ok = calc == blob[pos:pos + 32]
        pos += 32
    desc = blob[0x20:]
    info = {
        "segments": len(segs),
        "entry": f"0x{entry:08x}",
        "checksum_ok": csum == xor,
        "hash_appended": hash_appended,
        "sha256_ok": sha_ok,
        "length": pos,
    }
    if struct.unpack_from("<I", desc, 0)[0] == APP_DESC_MAGIC:
        info.update({
            "project": desc[48:80].split(b"\x00", 1)[0].decode("utf-8", "replace"),
            "version": desc[16:48].split(b"\x00", 1)[0].decode("utf-8", "replace"),
            "built": (desc[96:112].split(b"\x00", 1)[0].decode("utf-8", "replace") + " " +
                      desc[80:96].split(b"\x00", 1)[0].decode("utf-8", "replace")).strip(),
            "idf": desc[112:144].split(b"\x00", 1)[0].decode("utf-8", "replace"),
        })
    return pos, info


def main():
    src, outdir = sys.argv[1], sys.argv[2]
    data = open(src, "rb").read()
    parts = read_table(data, 0x8000)
    if not parts:
        print(f"{src}: no partition table at 0x8000")
        return 1
    os.makedirs(outdir, exist_ok=True)
    manifest = []
    print(f"{src}  ({len(data):,} bytes)")
    print(f"{'#':>2}  {'label':<10} {'type/sub':<14} {'offset':>8} {'region':>10} "
          f"{'extracted':>10}  detail")
    for p in parts:
        region = data[p["offset"]:p["offset"] + p["size"]]
        truncated = len(region) < p["size"]
        out = region
        detail = ""
        if p["ptype"] == 0:
            length, info = parse_image(region)
            if length:
                out = region[:length]
                detail = (f"{info['project']} {info['version']} | {info['built']} | "
                          f"{info['idf']} | segs={info['segments']} "
                          f"cksum={'ok' if info['checksum_ok'] else 'BAD'} "
                          f"sha256={'ok' if info['sha256_ok'] else ('n/a' if info['sha256_ok'] is None else 'BAD')}")
        else:
            used = len(region.rstrip(b"\xff"))
            if used == 0:
                detail = "empty (all 0xFF)"
            else:
                out = region[:align(used, 0x1000)]
                detail = f"{used} bytes used"
        if truncated:
            detail += f"  [source truncated: {len(region)}/{p['size']}]"
        sub = (APP_SUB if p["ptype"] == 0 else DATA_SUB).get(p["sub"], f"0x{p['sub']:02x}")
        kind = TYPES.get(p["ptype"], "unknown")
        name = f"{p['index']:02d}-{p['label'] or kind}-{kind}.bin"
        with open(os.path.join(outdir, name), "wb") as fh:
            fh.write(out)
        md5 = hashlib.md5(out).hexdigest()
        manifest.append({
            "index": p["index"], "label": p["label"], "type": kind, "subtype": sub,
            "offset": f"0x{p['offset']:x}", "region_size": p["size"],
            "extracted_size": len(out), "file": name, "md5": md5,
            "truncated_source": truncated, **(info if p["ptype"] == 0 and length else {}),
        })
        print(f"{p['index']:>2}  {p['label']:<10} {kind + '/' + sub:<14} "
              f"0x{p['offset']:06x} {p['size']:>10,} {len(out):>10,}  {detail}")
    with open(os.path.join(outdir, "manifest.json"), "w", encoding="utf-8") as fh:
        json.dump({"source": os.path.abspath(src), "source_size": len(data),
                   "source_md5": hashlib.md5(data).hexdigest(),
                   "partitions": manifest}, fh, ensure_ascii=False, indent=2)
    return 0


if __name__ == "__main__":
    sys.exit(main())
