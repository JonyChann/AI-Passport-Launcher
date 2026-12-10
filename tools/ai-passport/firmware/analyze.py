import struct, sys, hashlib

IMG = r"dump\ai-passport-full.bin"
data = open(IMG, "rb").read()
print("image size", len(data), hex(len(data)))
print("md5", hashlib.md5(data).hexdigest())

# --- partition table at 0x8000 ---
print("\n== partition table (0x8000) ==")
off = 0x8000
for i in range(0xB0 // 32):
    e = data[off + i * 32: off + (i + 1) * 32]
    if len(e) < 32:
        break
    magic, ptype, subtype = struct.unpack("<HBB", e[:4])
    if magic != 0x50AA:
        print(f"  entry {i}: magic {magic:#x} - end")
        break
    poff, psize = struct.unpack("<II", e[4:12])
    label = e[12:28].split(b"\x00")[0].decode("utf-8", "replace")
    flags = struct.unpack("<I", e[28:32])[0]
    print(f"  {label:12s} type={ptype:#04x} subtype={subtype:#04x} offset={poff:#08x} size={psize:#08x} ({psize/1024:.0f} KB) flags={flags:#x}")

# --- bootloader at 0x0 / 0x10000 ---
def esp_image_header(addr):
    h = data[addr:addr + 24]
    if len(h) < 24:
        return None
    magic, segs, mode, freq = struct.unpack("<BBBB", h[:4])
    entry = struct.unpack("<I", h[4:8])[0]
    if magic != 0xE9:
        return None
    return dict(magic=magic, segments=h[1], flash_mode=mode, flash_size_freq=h[3],
                entry=entry)

for a in (0x0, 0x10000, 0x20000, 0x100000, 0x200000, 0x300000):
    h = esp_image_header(a)
    print(f"\n@ {a:#08x}: " + (f"ESP image, segs={h['segments']} entry={h['entry']:#x}" if h else "no image magic"))

# --- app description (at app offset + 0x20) ---
def app_desc(base):
    p = base + 0x20
    magic = struct.unpack("<I", data[p:p + 4])[0]
    if magic != 0xABCD5432:
        return None
    ver = data[p + 16:p + 48].split(b"\x00")[0].decode("utf-8", "replace")
    proj = data[p + 48:p + 80].split(b"\x00")[0].decode("utf-8", "replace")
    tim = data[p + 80:p + 96].split(b"\x00")[0].decode("utf-8", "replace")
    dat = data[p + 96:p + 112].split(b"\x00")[0].decode("utf-8", "replace")
    idf = data[p + 112:p + 144].split(b"\x00")[0].decode("utf-8", "replace")
    return dict(version=ver, project=proj, time=tim, date=dat, idf=idf)

for base in (0x10000, 0x20000, 0x30000, 0x100000, 0x200000):
    d = app_desc(base)
    if d:
        print(f"\n== app @ {base:#08x} ==")
        for k, v in d.items():
            print(f"  {k}: {v}")
