"""Split a full-flash ESP image into flashable parts and build a
"software-only" image with the same shape as the reference Surprise_Full.bin
(bootloader + partition table head, then the application trimmed to its
real image length).

Usage:
  python tools/split_firmware.py <full.bin> <outdir> [--prefix name]

Outputs in <outdir>:
  00-bootloader.bin    bootloader image trimmed to its real length
  01-partition-table.bin
  02-nvs.bin
  03-phy_init.bin
  04-app.bin           application image trimmed to its real length
  05-software.bin      head (0x0..0x10000) + 04-app.bin  (see docs)
  manifest.json
"""
import hashlib
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from extract_software import parse_image, read_table, align  # noqa: E402

APP_DESC_MAGIC = 0xABCD5432


def desc_of(blob):
    """esp_app_desc_t fields for an application image (or None)."""
    d = blob[0x20:]
    if len(d) < 144 or struct.unpack_from("<I", d, 0)[0] != APP_DESC_MAGIC:
        return None
    return {
        "project": d[48:80].split(b"\x00", 1)[0].decode("utf-8", "replace"),
        "version": d[16:48].split(b"\x00", 1)[0].decode("utf-8", "replace"),
        "build_date": d[96:112].split(b"\x00", 1)[0].decode("utf-8", "replace"),
        "build_time": d[80:96].split(b"\x00", 1)[0].decode("utf-8", "replace"),
        "idf": d[112:144].split(b"\x00", 1)[0].decode("utf-8", "replace"),
    }


def md5(b):
    return hashlib.md5(b).hexdigest()


def write(outdir, name, blob):
    path = os.path.join(outdir, name)
    with open(path, "wb") as fh:
        fh.write(blob)
    return {"file": name, "size": len(blob), "md5": md5(blob)}


def main():
    src, outdir = sys.argv[1], sys.argv[2]
    prefix = "fw"
    if "--prefix" in sys.argv:
        prefix = sys.argv[sys.argv.index("--prefix") + 1]
    data = open(src, "rb").read()
    parts = read_table(data, 0x8000)
    os.makedirs(outdir, exist_ok=True)

    head_end = 0x10000
    entries = []

    bl_len, bl_info = parse_image(data[0:head_end]) or (None, None)
    bl = data[0:bl_len or 0x8000]
    entries.append({"name": "bootloader", "offset": "0x0", **write(outdir, "00-bootloader.bin", bl),
                    "note": f"image length {bl_len}" if bl_len else "raw 0x0..0x8000"})

    pt = data[0x8000:0x8000 + 0xC00]
    entries.append({"name": "partition-table", "offset": "0x8000",
                    **write(outdir, "01-partition-table.bin", pt)})

    by_label = {}
    for p in parts:
        by_label[p["label"] or p["type"]] = p

    nvs = by_label.get("nvs")
    if nvs:
        blob = data[nvs["offset"]:nvs["offset"] + nvs["size"]]
        used = len(blob.rstrip(b"\xff"))
        entries.append({"name": "nvs", "offset": f"0x{nvs['offset']:x}",
                        **write(outdir, "02-nvs.bin", blob), "note": f"{used} bytes used"})
    phy = by_label.get("phy_init")
    if phy:
        blob = data[phy["offset"]:phy["offset"] + phy["size"]]
        entries.append({"name": "phy_init", "offset": f"0x{phy['offset']:x}",
                        **write(outdir, "03-phy_init.bin", blob)})

    app = next((p for p in parts if p["ptype"] == 0), None)
    app_blob = b""
    app_info = {}
    if app:
        region = data[app["offset"]:app["offset"] + app["size"]]
        length, info = parse_image(region)
        app_blob = region[:length or len(region)]
        info = info or {}
        info.update(desc_of(app_blob) or {})
        info.pop("length", None)
        app_info = info
        entries.append({"name": "app", "offset": f"0x{app['offset']:x}",
                        "label": app["label"], **write(outdir, "04-app.bin", app_blob), **info})

    software = data[0:head_end] + app_blob
    entries.append({"name": "software-image", "offset": "0x0",
                    **write(outdir, "05-software.bin", software),
                    "note": "bootloader + partition table + trimmed app"})

    manifest = {
        "source": os.path.abspath(src),
        "source_size": len(data),
        "source_md5": md5(data),
        "prefix": prefix,
        "head_bytes": head_end,
        "app": app_info,
        "entries": entries,
    }
    with open(os.path.join(outdir, "manifest.json"), "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, ensure_ascii=False, indent=2)

    print(f"{src}  ({len(data):,} B, md5 {manifest['source_md5']})")
    for e in entries:
        extra = e.get("note", "")
        if e["name"] == "app":
            extra = (f"{e['project']} {e['version']} | {e['build_date']} {e['build_time']} | "
                     f"{e['idf']} | segments {e['segments']}")
        print(f"  {e['file']:<22} {e['size']:>10,} B  @{e['offset']:<8} md5 {e['md5']}  {extra}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
