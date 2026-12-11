# AI Passport (FoloToy) — hardware & bring-up notes

Drop-in board folder for the upstream M5 Launcher tree: copy the four files into
`boards/ai-passport/` of a 3.1.0 checkout (see `port/apply-port.ps1`), then the
`ai-passport` environment in `platformio.ini` builds it.

## At a glance

| Item | Value |
| --- | --- |
| MCU | ESP32-C3 (QFN32), 160 MHz |
| Flash | 8 MB, `dio`, 80 MHz — **no PSRAM** |
| Display | ST7789P3, 240×320, 4-wire SPI, no touch, **needs inversion** |
| Input | 3 keys on one ADC ladder (`GPIO0`); no encoder, no touch |
| Fuel gauge | CellWise CW2017 on I2C, address `0x63` |
| USB | native USB-Serial-JTAG (`303a:1001`); gone while the chip sleeps |
| SD slot / RTC / IMU | none |

## Display (SPI, `SPI_HOST = 1`)

| Signal | GPIO |
| --- | --- |
| SCLK | 8 |
| MOSI | 9 |
| MISO | — (not wired) |
| CS | 1 |
| DC | 20 |
| RST | — (tied to chip reset; use `-1`) |
| BL | 21 (active high, LEDC dimming) |

`Panel_ST7789`, `Bus_SPI`, rotation `0`, `SPI_MODE 0`, offset `0,0`, SPI clock
left at the LovyanGFX default. **`TFT_INVERTION=1` is mandatory** — the IPS panel
renders colour-inverted otherwise (white background, red/blue swapped).

## Keys — ADC ladder on GPIO0

Three keys share a resistor divider with its own 10k pull-up, so
`analogReadMilliVolts()` is the only input source. Internal pulls must stay off
(they shift the levels), attenuation is `ADC_11db`.

| Key | Measured | Window in `interface.cpp` |
| --- | --- | --- |
| Prev (up) | ≈ 0 mV | `0 … 150` (`AP_MV_UP_MAX`) |
| Next (down) | ≈ 300 mV | `150 … 447` (`AP_MV_DW_MAX`) |
| Select (confirm) | ≈ 595 mV | `447 … 1900` (`AP_MV_SEL_MAX`) |
| released | ≈ 3.0–3.3 V | anything above `1900` |

The windows are the midpoints between neighbouring levels; re-measure on a new
unit because the divider hangs off the 3V3 rail.

Reading strategy (see `interface.cpp`):

1. five `analogReadMilliVolts()` samples, take the **median** (kills LCD/DMA
   noise);
2. repeat that five times, 4 ms apart, and accept a key only if the last three
   samples agree — a sliding contact sweeps through the neighbouring windows for
   a few ms before settling.

`InputHandler()` is polled every 75 ms by the Launcher's own input task, so the
flags must be **level-triggered** (set again while the key is held) and must not
call `millis()`/`xTaskGetTickCount()` from the LVGL task. A 200 ms throttle keeps
one physical press from being counted twice; it is bypassed while
`LongPress` is owned by a long-press handler.

`GPIO0` is also the boot strap: holding **Prev** (0 mV) during reset puts the C3
into serial-boot mode. Handy for flashing, but do not treat the boot grip as a
key press at startup.

## Fuel gauge (CW2017)

| Signal | GPIO |
| --- | --- |
| SDA | 10 |
| SCL | 7 |

Address `0x63`, 400 kHz. `getBattery()` reads one byte of the SOC register
(`0x04`); values above 100 mean "still computing after wake" and are ignored. If
the gauge does not answer, polling stops and the Launcher keeps the last value —
it never blocks the UI.

## Partition table (`partitions.csv`)

| Name | Type | Offset | Size |
| --- | --- | --- | --- |
| `nvs` | data/nvs | 0x009000 | 20 KiB |
| `otadata` | data/ota | 0x00E000 | 8 KiB |
| `app0` | app/factory | 0x010000 | 2.5 MiB |
| `coredump` | data/coredump | 0x290000 | 64 KiB |

The Launcher lives in the `factory` slot so the stock ESP32-C3 bootloader boots it
by default. OTA apps are created on demand in the free space after `coredump`, and
`otadata` selects them; the Launcher's OTA flow then migrates the running image back
into `factory`.

## Bring-up gotchas

1. **Deep sleep removes the USB device.** Press a key to wake the unit before
   flashing, otherwise esptool reports the port as busy or absent.
2. **No panel reset line.** Do not assign `TFT_RST` to a GPIO; `-1` makes
   LovyanGFX do a software reset.
3. **Backlight is switched low-side**, so a high PWM value means bright.
4. **Colour inversion** is a panel property, not a bug in the driver — flip
   `TFT_INVERTION` if a different panel revision comes up inverted.
5. The stock firmware keeps a config blob around `0x11C6D0` and MP3 data above
   `0x3D0000` inside the app slot; flashing a Launcher build over that slot
   destroys them. Keep the 8 MB read-back (`firmware/original/`) if they matter.
