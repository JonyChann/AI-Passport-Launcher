import sys
import time

import serial

port = sys.argv[1] if len(sys.argv) > 1 else "COM8"
secs = float(sys.argv[2]) if len(sys.argv) > 2 else 8.0
s = serial.Serial(port, 115200, timeout=0.2)
time.sleep(0.3)
s.setDTR(False)  # IO0 high
s.setRTS(True)   # EN low -> reset
time.sleep(0.15)
s.setRTS(False)
end = time.time() + secs
buf = bytearray()
while time.time() < end:
    buf += s.read(4096)
s.close()
sys.stdout.write(buf.decode("utf-8", "replace"))
