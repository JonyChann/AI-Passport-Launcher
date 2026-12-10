"""Parse an ESP-IDF partition table and split a full-flash image into partitions.

Usage:
  python tools/split_partitions.py <full.bin> <outdir> [--table-offset 0x8000]

Outputs a JSON manifest plus one file per partition named
<NN>-<label>-<type>.bin, and prints a table.
"""
import json
import os
import struct
import sys

MAGIC = b"\xaa\x50"
TYPES = {0: "app", 1: "data"}
APP_SUBTYPES = {0x00: "factory", 0x10: "ota_0", 0x11: "ota_1", 0x20: "test"}
DATA_SUBTYPES = {
    0x00: "ota", 0x01: "phy", 0x02: "nvs", 0x03: "coredump", 0x04: "nvs_keys",
    0x05: "efuse", 0x06: "undefined", 0x80: "esphttpd", 0x81: "fat", 0x82: "spiffs",
    0x83: "littlefs", 0x84: "tee_ota", 0x99: "jffs",
}
IDF_APP_DESC_MAGIC = 0xABCD5432
ESP_IMAGE_MAGIC = 0xE9


def u32(b, off):
    return struct.unpack_from("<I", b, off)[0]


def u16(b, off):
    return struct.unpack_from("<H", b, off)[0]


def read_entries(data, table_off):
    entries = []
    for i in range(95):
        rec = data[table_off + i * 32: table_off + (i + 1) * 32]
        if len(rec) < 32 or rec[:2] != MAGIC:
            break
        ptype, subtype, offset, size = struct.unpack_from("<BBII", rec, 2)
        raw_label = rec[12:28]
        label = raw_label.split(b"\x00", 1)[0].decode("utf-8", "replace")
        flags = u32(rec, 28)
        entries.append({
            "index": i,
            "label": label,
            "type": TYPES.get(ptype, f"0x{ptype:02x}"),
            "subtype": (APP_SUBTYPES.get(subtype, "app") if ptype == 0
                        else DATA_SUBTYPES.get(subtype, f"0x{subtype:02x}")),
            "offset": offset,
            "size": size,
            "flags": flags,
        })
    return entries


def app_info(blob):
    """Decode the esp_app_desc_t that follows the image header."""
    if len(blob) < 0x100 + 128 or blob[0] != ESP_IMAGE_MAGIC:
        return None
    desc = blob[0x20:]
    if u32(desc, 0) != IDF_APP_DESC_MAGIC:
        return None
    version = desc[16:48].split(b"\x00", 1)[0].decode("utf-8", "replace")
    name = desc[48:80].split(b"\x00", 1)[0].decode("utf-8", "replace")
    t = desc[80:96].split(b"\x00", 1)[0].decode("utf-8", "replace")
    date = desc[96:112].split(b"\x00", 1)[0].decode("utf-8", "replace")
    idf = desc[112:144].split(b"\x00", 1)[0].decode("utf-8", "replace")
    return {"project": name, "version": version, "built": f"{date} {t}", "idf": idf}


def main():
    src = sys.argv[1]
    outdir = sys.argv[2] if len(sys.argv) > 2 else None
    table_off = 0x8000
    args = sys.argv[3:]
    for i, a in enumerate(args):
        if a == "--table-offset":
            table_off = int(args[i + 1], 0)

    data = open(src, "rb").read()
    entries = read_entries(data, table_off)
    if not entries:
        print(f"{src}: no partition table at 0x{table_off:x}")
        return 1

    rows = []
    for e in entries:
        chunk = data[e["offset"]: e["offset"] + e["size"]]
        row = dict(e)
        row["present"] = len(chunk) == e["size"]
        row["all_ff"] = chunk.count(b"\xff") == len(chunk)
        row["used"] = len(chunk.rstrip(b"\xff")) if chunk else 0
        info = app_info(chunk) if e["type"] == "app" else None
        if info:
            row.update(info)
        rows.append((row, chunk))

    if outdir:
        os.makedirs(outdir, exist_ok=True)
        manifest = []
        for row, chunk in rows:
            name = f"{row['index']:02d}-{row['label'] or row['type']}-{row['type']}.bin"
            path = os.path.join(outdir, name)
            with open(path, "wb") as fh:
                fh.write(chunk)
            item = {k: row[k] for k in ("index", "label", "type", "subtype",
                                        "offset", "size", "used")}
            item["file"] = name
            if "project" in row:
                item.update({k: row[k] for k in ("project", "version", "built", "idf")})
            manifest.append(item)
        with open(os.path.join(outdir, "manifest.json"), "w", encoding="utf-8") as fh:
            json.dump({"source": src, "size": len(data), "partitions": manifest},
                      fh, ensure_ascii=False, indent=2)

    print(f"{src}  ({len(data)} bytes)")
    print(f"{'#':>2}  {'label':<12} {'type/sub':<14} {'offset':>8} {'size':>9} {'used':>9}  info")
    for row, _ in rows:
        info = ""
        if "project" in row:
            info = f"{row['project']} {row['version']} | {row['built']} | {row['idf']}"
        elif row["all_ff"]:
            info = "empty (0xFF)"
        print(f"{row['index']:>2}  {row['label']:<12} {row['type'] + '/' + row['subtype']:<14} "
              f"0x{row['offset']:06x} {row['size']:>9} {row['used']:>9}  {info}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
