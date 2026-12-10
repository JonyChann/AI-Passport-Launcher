import io

p = r'src\M5-Launcher-main\boards\ai-passport\interface.cpp'
s = io.open(p, encoding='utf-8').read()
start = s.index('static int readKey() {')
end = s.index('/*********************************************************************\n** Function: powerOff')
new = '''// The three keys sit on one resistor ladder, so a press is decoded from the
// voltage window. Median of five samples keeps motor/LCD noise out.
static int readRawKey() {
  uint16_t mv[5];
  for (int i = 0; i < 5; i++) mv[i] = analogReadMilliVolts(AP_BTN_PIN);
  for (int i = 1; i < 5; i++) {
    uint16_t v = mv[i];
    int j = i - 1;
    while (j >= 0 && mv[j] > v) {
      mv[j + 1] = mv[j];
      j--;
    }
    mv[j + 1] = v;
  }
  uint16_t median = mv[2];
  if (median <= AP_MV_UP_MAX) return KEY_UP;
  if (median <= AP_MV_DW_MAX) return KEY_DOWN;
  if (median <= AP_MV_SEL_MAX) return KEY_SEL;
  return KEY_NONE;
}

// A bouncing contact sweeps through the neighbouring windows, so a key only
// counts after a few consecutive identical readings.
static int readKey() {
  static int stable = KEY_NONE;
  static int sample = KEY_NONE;
  static uint8_t agree = 0;

  int raw = readRawKey();
  if (raw == sample) {
    if (agree < 250) agree++;
  } else {
    sample = raw;
    agree = 0;
  }
  if (agree >= 2) stable = sample;
  return stable;
}

/*********************************************************************
** Function: InputHandler
** Handles the variables PrevPress, NextPress, SelPress, AnyKeyPress and EscPress
**********************************************************************/
void InputHandler(void) {
  int key = readKey();
  if (key == KEY_NONE) return;

  if (!wakeUpScreen()) {
    AnyKeyPress = true;
  } else {
    return;  // the press only turned the screen back on
  }

  // The flags stay set while the key is held: display.cpp turns a held Prev
  // longer than 700 ms into "leave this menu", and consumes short presses with
  // check(). Blocking here would freeze that long-press timer.
  if (key == KEY_UP) {
    PrevPress = true;
    EscPress = true;
  } else if (key == KEY_DOWN) {
    NextPress = true;
  } else if (key == KEY_SEL) {
    SelPress = true;
  }
}

'''
s = s[:start] + new + s[end:]
io.open(p, 'w', encoding='utf-8', newline='').write(s)
print('rewritten, lines:', len(s.splitlines()))
