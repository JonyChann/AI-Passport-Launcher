import struct, sys, time, hashlib, os
import esptool

PORT = sys.argv[1] if len(sys.argv) > 1 else 'COM8'
OUT = sys.argv[2] if len(sys.argv) > 2 else 'dump/ai-passport-full.bin'
TOTAL = 0x800000
UNIT = 0x8000          # bytes per read command
BLOCK = 0x400          # stub block size per packet
INFLIGHT = 2
INIT_BAUD = 115200

esp = esptool.detect_chip(PORT, INIT_BAUD, 'default_reset', False, 5)
print('chip', esp.CHIP_NAME, esp.get_chip_description(), flush=True)
esp = esp.run_stub()
print('stub running', flush=True)

# erase output
try:
    os.remove(OUT)
except OSError:
    pass
f = open(OUT, 'wb')

def cmd_read(esp, off, size):
    esp.check_command('read flash', esp.ESP_READ_FLASH,
                      struct.pack('<IIII', off, size, BLOCK, INFLIGHT))
    data = b''
    while len(data) < size:
        p = esp.read()
        data += p
        if len(data) < size and len(p) < BLOCK:
            raise esptool.FatalError('short packet %x' % len(p))
    return data

t0 = time.time()
fails = 0
off = 0
while off < TOTAL:
    size = min(UNIT, TOTAL - off)
    for attempt in range(12):
        try:
            d = cmd_read(esp, off, size)
            assert len(d) == size
            f.write(d); f.flush()
            break
        except Exception as e:
            fails += 1
            print('retry @0x%x (%s) attempt %d: %r' % (off, hex(size), attempt, e), flush=True)
            time.sleep(0.3)
            try:
                esp.sync()
            except Exception as e2:
                print('  resync failed %r' % (e2,), flush=True)
                time.sleep(1)
    else:
        print('GIVING UP at 0x%x' % off, flush=True)
        break
    off += size
    if off % 0x40000 == 0:
        el = time.time() - t0
        print('progress 0x%x / 0x%x  %.1fs  %.1f KB/s  fails=%d' % (off, TOTAL, el, off/1024/el, fails), flush=True)
f.close()
print('dump done in %.1fs, fails=%d' % (time.time()-t0, fails), flush=True)

md5 = hashlib.md5(open(OUT, 'rb').read()).hexdigest()
print('file md5', md5, flush=True)
try:
    dev = esp.flash_md5sum(0, TOTAL)
    print('dev  md5', dev, flush=True)
    print('MATCH' if dev == md5 else 'MISMATCH', flush=True)
except Exception as e:
    print('md5 cmd failed %r' % (e,), flush=True)
esp.hard_reset()
