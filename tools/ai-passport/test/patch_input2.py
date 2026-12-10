import io

p = r'src\M5-Launcher-main\boards\ai-passport\interface.cpp'
s = io.open(p, encoding='utf-8').read()
start = s.index('/*********************************************************************\n** Function: InputHandler')
end = s.index('/*********************************************************************\n** Function: powerOff')

new = '''static void emitKey(int key) {
  if (key == KEY_UP) {
    PrevPress = true;
    EscPress = true;
  } else if (key == KEY_DOWN) {
    NextPress = true;
  } else if (key == KEY_SEL) {
    SelPress = true;
  }
}

static void clearKeys() {
  PrevPress = false;
  EscPress = false;
  NextPress = false;
  SelPress = false;
}

/*********************************************************************
** Function: InputHandler
** Handles the variables PrevPress, NextPress, SelPress, AnyKeyPress and EscPress
**********************************************************************/
void InputHandler(void) {
  static int held = KEY_NONE;
  static uint32_t pressAt = 0;
  static uint32_t lastRepeat = 0;

  int key = readKey();
  if (key == KEY_NONE) {
    // release: drop the flags we own, otherwise a long press that already left
    // a menu would keep the flag alive in the next one and cascade backwards
    held = KEY_NONE;
    clearKeys();
    return;
  }

  if (key != held) {
    // fresh press
    held = key;
    pressAt = lastRepeat = millis();
    if (wakeUpScreen()) {  // the press only turns the screen back on
      held = KEY_NONE;
      return;
    }
    AnyKeyPress = true;
    emitKey(key);
    // one event per tap: hide contact bounce and the light 200 ms touch that
    // otherwise walks through several menu entries
    while ((millis() - pressAt) < 250 && readKey() == key) delay(5);
    return;
  }

  // still held: keep Up alive so display.cpp can count to its 700 ms long
  // press, and let Down repeat for scrolling; Select never repeats.
  if (key == KEY_UP) {
    emitKey(KEY_UP);
  } else if (key == KEY_DOWN && millis() - lastRepeat >= 150) {
    lastRepeat = millis();
    emitKey(KEY_DOWN);
  }
}

'''
s = s[:start] + new + s[end:]
io.open(p, 'w', encoding='utf-8', newline='').write(s)
print('patched, lines:', len(s.splitlines()))
