import sys
import time

import serial

port = sys.argv[1] if len(sys.argv) > 1 else "COM8"
secs = float(sys.argv[2]) if len(sys.argv) > 2 else 60.0
out = sys.argv[3] if len(sys.argv) > 3 else None

s = serial.Serial(port, 115200, timeout=0.2)
time.sleep(0.2)
try:
    s.reset_input_buffer()
except Exception:
    pass

start = time.time()
lines = []
buf = b""
while time.time() - start < secs:
    try:
        chunk = s.read(512)
    except Exception:
        time.sleep(0.05)
        continue
    if not chunk:
        continue
    buf += chunk
    while b"\n" in buf:
        raw, buf = buf.split(b"\n", 1)
        text = raw.decode("utf-8", "replace").rstrip("\r\x00")
        if text.strip():
            stamp = time.time() - start
            lines.append(f"{stamp:7.2f} {text}")
s.close()

data = "\n".join(lines)
print(data)
if out:
    with open(out, "w", encoding="utf-8") as fh:
        fh.write(data)
