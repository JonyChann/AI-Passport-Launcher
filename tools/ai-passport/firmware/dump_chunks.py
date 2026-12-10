import subprocess, os, sys, hashlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = sys.executable
ESPT = os.path.join(ROOT, 'tools', 'pylibs', 'esptool-4.7.0', 'esptool.py')
PORT = 'COM8'
TOTAL = 0x800000
CHUNK = 0x40000
OUT = os.path.join(ROOT, 'dump', 'ai-passport-full.bin')
PART = os.path.join(ROOT, 'dump', 'part.bin')
LOG = os.path.join(ROOT, 'dump', 'dump.log')

env = dict(os.environ)
env['PYTHONPATH'] = os.pathsep.join([
    os.path.join(ROOT, 'tools', 'pylibs'),
    os.path.join(ROOT, 'tools', 'pylibs', 'esptool-4.7.0'),
    os.path.join(ROOT, 'tools', 'pylibs', 'lib'),
])

def log(msg):
    print(msg, flush=True)
    with open(LOG, 'a', encoding='utf-8') as f:
        f.write(msg + '\n')

if os.path.exists(OUT) and os.path.getsize(OUT) == TOTAL:
    log('already complete')
    sys.exit(0)

start = 0
if os.path.exists(OUT):
    start = os.path.getsize(OUT) // CHUNK * CHUNK
    log('resuming at 0x%x' % start)

out = open(OUT, 'r+b' if os.path.exists(OUT) else 'w+b')
out.seek(start)
out.truncate()

off = start
while off < TOTAL:
    size = min(CHUNK, TOTAL - off)
    ok = False
    for attempt in range(8):
        baud = 230400 if attempt < 4 else 115200
        if os.path.exists(PART):
            os.remove(PART)
        cmd = [PY, ESPT, '--port', PORT, '--baud', str(baud),
               '--before', 'default_reset', '--after', 'no_reset',
               'read_flash', hex(off), hex(size), PART]
        r = None
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=240)
        except subprocess.TimeoutExpired:
            r = None
        good = os.path.exists(PART) and os.path.getsize(PART) == size
        if r is None:
            log('chunk 0x%x len 0x%x attempt %d baud %d TIMEOUT'
                % (off, size, attempt, baud))
        else:
            log('chunk 0x%x len 0x%x attempt %d baud %d rc=%d size=%s'
                % (off, size, attempt, baud, r.returncode,
                   os.path.getsize(PART) if os.path.exists(PART) else 'none'))
        if not good and r is not None:
            tail = (r.stdout or '')[-300:] + (r.stderr or '')[-300:]
            log('   fail: ' + tail.replace('\n', ' | '))
        if good:
            with open(PART, 'rb') as f:
                out.write(f.read())
            out.flush()
            ok = True
            break
    if not ok:
        log('GIVING UP at 0x%x' % off)
        break
    off += size
    log('progress 0x%x/0x%x' % (off, TOTAL))

out.close()
if os.path.getsize(OUT) == TOTAL:
    md5 = hashlib.md5(open(OUT, 'rb').read()).hexdigest()
    log('complete, md5=%s' % md5)
else:
    log('incomplete, size=%d' % os.path.getsize(OUT))
