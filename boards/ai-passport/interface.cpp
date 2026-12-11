#include "hal/bright/bright.h"
#include "idf/launcher_platform.h"
#include "powerSave.h"
#include <Wire.h>
#include <interface.h>

/***************************************************************************************
** FoloToy AI Passport (ESP32-C3, 8 MB flash, 240x320 ST7789P3)
**
** Hardware facts: src/ai-passport-main/components/bsp/include/bsp_pins.h
**  - LCD: MOSI 9, SCLK 8, CS 1, DC 20, RST tied to 3.3V (soft reset), BL 21 (PWM)
**  - Keys: up/down/select share ADC1_CH0 = GPIO0 through a resistor ladder,
**          up ~0 mV, down ~300 mV, select ~595 mV, released ~3300 mV
**  - Fuel gauge: CW2017 on I2C 0x63 (SDA 10 / SCL 7)
***************************************************************************************/

#define AP_BTN_PIN 0

#define AP_MV_UP_MAX 150   // up:  0 .. 150 mV
#define AP_MV_DW_MAX 447   // down: 150 .. 447 mV
#define AP_MV_SEL_MAX 1900 // select: 447 .. 1900 mV; above that the ladder is open
#ifndef AP_KEY_DEBUG
#define AP_KEY_DEBUG 0 // bring-up telemetry off for the shipped build
#endif

#define KEY_NONE 0
#define KEY_UP 1
#define KEY_DOWN 2
#define KEY_SEL 3

#define CW2017_ADDR 0x63
#define CW_REG_SOC 0x04

// The gauge sits on its own bus pins (shared with the ES8311 codec), not on the
// generic ESP32-C3 variant's default SDA/SCL. Those defaults are GPIO8/9, which
// this board uses for the display SPI, so Wire.begin(SDA, SCL) wired I2C to the
// panel and every gauge read failed, pinning the icon at its 100% default.
#define AP_I2C_SDA 10
#define AP_I2C_SCL 7

// Last valid state of charge; negative until the first successful read.
static int s_batt_value = -1;
// Back-off after a failed transaction: retry instead of latching the fallback.
static uint32_t s_batt_retry_at = 0;

// The ladder is read as a burst of five samples; the median kills LCD/DMA noise
// and the four millisecond spacing lets one poll tell a settled key apart from
// the short sweep a sliding contact makes through the neighbouring windows
// (pressing Up momentarily reads Select, then Down, before it settles at 0 mV).
static int readMedianKey() {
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

// A key counts only once it survives three consecutive samples (about 8 ms):
// anything shorter is the contact sweeping through another window.
static int readKey() {
    int k[5];
    for (int i = 0; i < 5; i++) {
        k[i] = readMedianKey();
        if (i < 4) delayMicroseconds(4000);
    }
    if (k[4] == KEY_NONE) return KEY_NONE; // release is immediate
    if (k[4] == k[3] && k[3] == k[2]) return k[4];
    return KEY_NONE;
}

/***************************************************************************************
** Function name: _setup_gpio()
** Location: main.cpp
** Description:   initial setup for the device
***************************************************************************************/
void _setup_gpio() {
    // The key ladder has its own 10k pull-up; internal pulls would ruin the levels.
    pinMode(AP_BTN_PIN, INPUT);
    gpio_pulldown_dis((gpio_num_t)AP_BTN_PIN);
    gpio_pullup_dis((gpio_num_t)AP_BTN_PIN);
    analogSetPinAttenuation(AP_BTN_PIN, ADC_11db);

    // CW2017 fuel gauge (the ES8311 codec shares this bus and stays silent here)
    Wire.begin(AP_I2C_SDA, AP_I2C_SCL, 400000);
    Wire.setTimeOut(20);

    // keep the backlight off until the UI has drawn its first frame
    hal_bright_attach(TFT_BL);
    hal_bright_set(TFT_BL, 0);
}

void _post_setup_gpio() {}

/***************************************************************************************
** Function name: getBattery()
** location: display.cpp
** Description:   Delivers the battery value from 1-100, read from the CW2017 gauge
***************************************************************************************/
int getBattery() {
    const uint32_t now = launcherMillis();
    if (now < s_batt_retry_at) return s_batt_value;

    uint8_t soc = 0;
    bool ok = false;
    Wire.beginTransmission(CW2017_ADDR);
    Wire.write(CW_REG_SOC);
    if (Wire.endTransmission(false) == 0 && Wire.requestFrom((uint8_t)CW2017_ADDR, (uint8_t)1) == 1) {
        soc = Wire.read();
        ok = soc <= 100; // 0xFF: the gauge is still computing after wake/reset
    }

    if (ok) {
        s_batt_value = soc;
        s_batt_retry_at = 0;
    } else {
        // A transient bus error must not freeze the icon for the whole session.
        s_batt_retry_at = now + 5000;
    }
    return s_batt_value;
}

/*********************************************************************
** Function: setBrightness
** location: settings.cpp
** set brightness value (LEDC PWM on the backlight pin)
**********************************************************************/
void _setBrightness(uint8_t brightval) { hal_bright_set(TFT_BL, brightval); }

/*********************************************************************
** Function: InputHandler
** resetGlobals() clears the flags before every poll, so they are set again
** for as long as the key is down. The 200 ms throttle (bypassed while a
** screen owns LongPress) is what keeps one physical press from being seen
** as several, exactly like hal_buttons_poll_3().
**********************************************************************/
void InputHandler(void) {
    static uint32_t lastActive = 0;
    if (launcherMillis() - lastActive < 200 && !LongPress) return;

    int key = readKey();
    // Safety net: a menu path that sets the global LongPress flag and jumps out
    // without clearing it would disable the HAL throttle for every screen after
    // that (Up appears dead, Down auto-repeats). Once nothing is pressed, drop it.
    static uint32_t lastKeySeen = 0;
    if (key != KEY_NONE) lastKeySeen = launcherMillis();
    else if (LongPress && launcherMillis() - lastKeySeen > 300) LongPress = false;

    bool prev = key == KEY_UP;
    bool next = key == KEY_DOWN;
    bool sel = key == KEY_SEL;

    if (prev || next || sel) {
        lastActive = launcherMillis();
        if (wakeUpScreen()) return; // the press only turns the screen back on
        AnyKeyPress = true;
#if AP_KEY_DEBUG
        Serial.printf(
            "[evt] %d mv=%u t=%lu lp=%d\n",
            key,
            (unsigned)analogReadMilliVolts(AP_BTN_PIN),
            (unsigned long)millis(),
            LongPress ? 1 : 0
        );
#endif
    } else {
        AnyKeyPress = false;
    }
    PrevPress = prev;
    NextPress = next;
    SelPress = sel;
}

/*********************************************************************
** Function: powerOff
** location: mykeyboard.cpp
** There is no PMIC on this board: park in deep sleep until a key pulls
** GPIO0 low.
**********************************************************************/
void powerOff() {
    tft->fillScreen(BLACK);
    tft->setTextColor(FGCOLOR, BGCOLOR);
    tft->setTextSize(FM);
    tft->drawCentreString("Power Off", tftWidth / 2, tftHeight / 2, FM);
    delay(800);

    _setBrightness(0);

    // a held key would satisfy the wake condition immediately
    while (readKey() != KEY_NONE) delay(50);

    // ESP32-C3 has no RTC IO EXT1 source; its GPIO wakeup for (deep) sleep goes
    // through the HP-peripheral-power-down helper. The key ladder pulls GPIO0 low.
#if defined(SOC_GPIO_SUPPORT_HP_PERIPH_PD_SLEEP_WAKEUP)
    esp_sleep_enable_gpio_wakeup_on_hp_periph_powerdown(1ULL << AP_BTN_PIN, ESP_GPIO_WAKEUP_GPIO_LOW);
#endif
    esp_deep_sleep_start();
}

/*********************************************************************
** Function: checkReboot
** location: mykeyboard.cpp
** No dedicated power button, so there is no long-press shutdown here.
**********************************************************************/
void checkReboot() {}

void reboot() { ESP.restart(); }
