import io

p = r'src\M5-Launcher-main\src\display.cpp'
s = io.open(p, encoding='utf-8').read()

old_offset = """  int offset=0;
  if(index>2) offset=index-2;"""
new_offset = """  int offset=0;
#ifndef MAIN_MENU_GRID
  if(index>2) offset=index-2;
#endif"""
assert old_offset in s
s = s.replace(old_offset, new_offset, 1)

old_loop = """    for (int i = 0; i < 3; ++i) {
        int x = border / 2 + i * ((tftWidth-20) / 3) + 10;
        int y = 20 + border + 10;
        int w = (tftWidth-20) / 3 - border;
        int h = (tftHeight-20) / 2;
        drawSection(x, y, w, h, colors[i+offset], texts[i+offset], index == (i + offset));
    }"""
new_loop = """#ifdef MAIN_MENU_GRID
    // Every entry on screen at once: two columns, three rows (the panel is
    // 240x320, tall enough for the whole menu without scrolling).
    {
      const int gap = 6;
      const int cols = 2;
      const int rows = (5 + cols - 1) / cols;
      const int top = 32;
      const int bottom = 26;  // hint line is drawn at tftHeight-25
      int w = (tftWidth - 20 - gap * (cols - 1)) / cols;
      int h = (tftHeight - top - bottom - gap * (rows - 1)) / rows;
      for (int i = 0; i < 5; ++i) {
        int x = 10 + (i % cols) * (w + gap);
        int y = top + (i / cols) * (h + gap);
        drawSection(x, y, w, h, colors[i], texts[i], index == i);
      }
    }
#else
    for (int i = 0; i < 3; ++i) {
        int x = border / 2 + i * ((tftWidth-20) / 3) + 10;
        int y = 20 + border + 10;
        int w = (tftWidth-20) / 3 - border;
        int h = (tftHeight-20) / 2;
        drawSection(x, y, w, h, colors[i+offset], texts[i+offset], index == (i + offset));
    }
#endif"""
assert old_loop in s
s = s.replace(old_loop, new_loop, 1)
io.open(p, 'w', encoding='utf-8', newline='').write(s)
print('display.cpp patched')
