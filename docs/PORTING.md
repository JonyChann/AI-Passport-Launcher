# AI Passport ↔ M5 Launcher 移植说明（3.1.0）

> **历史路径说明**：本文是移植过程记录，部分命令仍使用移植工作区的 `dump\`、`out\`、
> `tools\`、`p\` 等路径。它们现在对应：`dump\ai-passport-full.bin` →
> `firmware/original/ai-passport-full.bin`；`out\ai-passport-parts\` →
> `firmware/original/parts/`；`out\surprise-parts\` → `firmware/reference-surprise/parts/`；
> `out\ai-passport-*3.1.0*.bin` → `firmware/launcher/`；`src\M5Launcher-3.1.0` → 仓库根目录；
> 板级文件 → `boards/ai-passport/`；补丁 → `tools/ai-passport/patches/`。

工作目录：仓库根（下文相对路径都以它为基准）
日期：2026-12-10　设备：FoloToy AI Passport（ESP32-C3，8 MB Flash，无 PSRAM / 无触摸 / 无 SD）

## 0. 现状速览

| 项目 | 值 |
| --- | --- |
| 固件 | M5 Launcher **3.1.0**（本仓库根目录；上游 `bmorcelli/M5Stick-Launcher` tag 3.1.0 + 本移植） |
| 环境名 | `ai-passport`（`boards/ai-passport/`，已设为根 `platformio.ini` 的默认环境，并加入 `.github/workflows/main.yml` 构建矩阵） |
| 当前烧写 | `out\ai-passport-launcher-3.1.0.bin`（1 157 296 B，FF5D03F8526124A2C8E0C0D09EC8D96F）+ `out\ai-passport-bootloader-3.1.0.bin`（22 096 B，D4635C221A4CF62DC2A012264091AC46）+ `out\ai-passport-partitions-3.1.0.bin`（3 072 B，1FCD6D33DD7ADA904CE9FC084C02CDB9） |
| 一体包 | `out\ai-passport-launcher-3.1.0-merged.bin`（1 222 832 B，06EB91B9E5300DACF8F56F794EBC4EF9，直接从 0x0 写） |
| 占用 | RAM 12.4 %（40 648 B）、Flash 13.6 %（1 144 160 B），app 分区 2.5 MB（OTA 可用） |
| 在线安装 | 主菜单「OTA（在线安装）」按需求关闭（`DISABLE_OTA=1`）；WebUI 里的 `/UPDATE` 上传安装保留 |
| 原厂固件备份 | `dump\ai-passport-full.bin`，芯片侧 MD5 `409ebeadb834819aaad637e55695a941` |

## 1. 固件提取（已完成，常规手段）

串口引导装载器即可整片读回，不需要拆机。

| 项目 | 值 |
| --- | --- |
| 工具 | `esptool`（`python -m pip install esptool`；移植时使用 4.7.0） |
| 端口 / 波特率 | COM8，115 200 握手 → 230 400 分块读 |
| 产物 | `dump\ai-passport-full.bin`（8 388 608 B，0x000000–0x800000） |
| 校验 | `409ebeadb834819aaad637e55695a941`（`dump\dump.log` 末行） |
| 断电续传 | 每块 0x40000 校验并重试，可随时重跑 `python dump\dump_chunks.py` |

恢复原厂固件：

```bash
python -m esptool --chip esp32c3 -p /dev/cu.usbmodem* -b 460800 \
  write_flash --flash_mode dio --flash_freq 80m --flash_size 8MB 0x0 firmware/original/ai-passport-full.bin
```

## 2. 硬件事实（来源：`src\ai-passport-main\components\bsp\include\bsp_pins.h`）

- 屏幕：240×320 ST7789P3，4 线 SPI —— SCLK 8、MOSI 9、CS 1、DC 20、RST 接 3.3 V（只能软复位）、背光 21（PWM）。面板**需要** `TFT_INVERTION=1`，否则整体反色发白。
- 按键：Up / Down / Select 共用电阻分压梯，接 ADC1_CH0 = GPIO0：Up ≈ 0 mV、Down ≈ 300 mV、Select ≈ 595 mV、松开读 ≈ 2 970 mV（11 dB 衰减下 3.3 V 饱和）。滑动接点从松开压到 0 mV 时会依次扫过 Select、Down 窗口。
- 电池：CW2017 电量计，I2C 0x63（SDA 10 / SCL 7），SOC 寄存器 0x04。
- USB：ESP32-C3 原生 USB-Serial-JTAG（USBSER 驱动）。**芯片一旦休眠，COM 口会从系统里消失**（`HARDWARE\DEVICEMAP\SERIALCOMM` 里整个没有），按任意键唤醒或拔插 USB 才会回来；所以烧写脚本要"等端口出现再烧"。

## 3. 移植产物（相对仓库根目录）

| 文件 | 内容 |
| --- | --- |
| `boards/ai-passport/platformio.ini` | 环境定义：`board = esp32c3`、自定义分区表、`ARDUINO_USB_CDC_ON_BOOT`、`DEVICE_NAME="AI Passport"`、`HAS_3_BUTTONS=1`、`MAIN_MENU_GRID=1`、`DIMMER_SETUP=20`、`DISABLE_SDCARD_ICON=1`、`DISABLE_OTA=1`（关掉主菜单的「OTA 在线安装」；WebUI 的 `/UPDATE` 走 `idf_update.h`，不受它影响）、LovyanGFX 面板/总线/引脚宏（含 `TFT_INVERTION=1`） |
| `boards/ai-passport/interface.cpp` | ADC 三键解码、按键轮询（对齐官方 `hal_buttons_poll_3` 语义）、CW2017 电量、LEDC 背光、C3 深睡关机/唤醒 |
| `boards/ai-passport/lovyan_compat.h` | LovyanGFX 兼容垫片（面板类/总线类选择） |
| `boards/ai-passport/partitions.csv` | nvs 0x9000/0x5000、otadata 0xE000/0x2000、app0 0x10000/0x280000、coredump 0x290000/0x10000（保留 OTA 分区，供 WebUI 上传安装用） |
| `platformio.ini`（根） | 注册 `env:ai-passport`，并将其设为默认构建环境 |
| `src/display.cpp` | `MAIN_MENU_GRID`：主菜单从一行三格横滑改成 2 列平铺；`loopVersions()` 长按退出时补 `LongPress = false;`（修上游泄漏，见 §8） |
| `.github/workflows/main.yml` | 已把 `ai-passport` 加入构建矩阵 |

## 4. 构建环境（历史记录：Windows 沙箱补丁）

> 下面这些补丁只服务于原移植用的 Windows 沙箱。macOS / Linux 或普通 Windows 上直接
> 在仓库根执行 `pio run -e ai-passport` 即可，不需要它们。

工作目录不能写系统临时目录，也不能用 pip 的默认流程，因此整套工具链都落在工作区内：

1. **`tools\pysite\sitecustomize.py`**：把 `tempfile.mkdtemp/mkstemp` 换成默认权限创建。DSH 沙箱用受限令牌跑进程，Windows 上 `mkdir(0o700)` 写出的 DACL 只给登录用户 SID，进程随后"无权访问自己的临时目录"，pip 会死在 `pip-unpack-xxxx`。
2. **`tools\pio.cmd`**：统一入口，设置 `PYTHONPATH=tools\pysite;tools\pio`、`PLATFORMIO_CORE_DIR=<工作区>\p`、`TMP/TEMP=tools\tmp`、git 走 openssl 后端、HTTP 走本机代理，然后 `python -m platformio`。
3. **PIO Core 6.2 + Python 3.14 不兼容**：`p\penv` 里用 `uv` 装了独立 Python 3.13，并给 `p\platforms\espressif32\builder\scripts\libs_pioarduino.py` 打补丁（`core_dir()` 指向 `p`、`cache_dir()` 指向 `bc31`）。
4. **库依赖不落 `.piopm`**：3.1.0 的 `lib/` 是 submodule 形式，从 zip 解压后 PIO 会把它们当"未登记库"而跳过。手工写入各库 `.piopm`（`{"name":..., "version":..., "spec":...}`）即可。
5. **Windows 路径长度**：平台包解压会长于 260 字符，必要时用 `\\?\` 前缀的 Python 解压（`tools\extract_longpaths.py`）。
6. **链接后不生成 `firmware.bin`**：PIO 6.2 + SCons 4.11.1 下 `SCons\Action.py` 的 `print_cmd_line` 对 `_Null` 做 `sys.stdout.write(s + "\n")` 抛 `TypeError`，改成 `str(s)`。
7. 3.0.0 时期的 `tools\trim_framework_includes.py`（框架 `-I` 过多导致 `cc1plus` 起不来）在 3.1.0 + core 4.x 上**不再需要**。

## 5. 按键实现要点

- 先一次采 5 个 ADC 值（间隔 4 ms），要求 `k[4]==k[3]==k[2]`（≈8 ms 稳定）才认；`k[4]==KEY_NONE` 立刻算松开。这样"按一下"不会因为接点扫过 Select/Down 窗口而被拆成 3 次。
- 轮询语义对齐官方 `src\hal\inputs\buttons.cpp: hal_buttons_poll_3()`：每 200 ms 只吞一次按下（`!LongPress` 时才节流）、按住期间每次轮询都重新置位 `PrevPress/NextPress/SelPress` 并在松开时清零，`AnyKeyPress` 同步维护——这样界面自己的"按住 700 ms"计时才能成立。
- 板级宏必须用 **`HAS_3_BUTTONS`**（复数）。3.1.0 的 `main.cpp`、`mykeyboard.cpp` 只认复数；`boards\_New-Device-Model` 模板里写的 `-D HAS_3_BUTTON=1` 是模板自身的笔误（本移植已按复数实现，见 §8）。
- 全局 `LongPress` 泄漏会让 HAL 节流失效：按住下键会每轮询都触发一次（表现为"去抖失灵"），上键则因为 `LongPressTmp` 是陈旧时间戳而永远进不了短按分支（表现为"上键失灵"）。除了修 `display.cpp` 的泄漏点，`interface.cpp` 还加了一道安全网：没有按键按下且 `LongPress` 已持续 >300 ms 时强制清零。

## 6. 构建与烧写

```bash
# 在仓库根目录编译（ai-passport 已是默认环境）
pio run -e ai-passport

# 烧写：bootloader + 分区表 + 固件（设备必须先唤醒，否则串口不存在）
python -m esptool --chip esp32c3 -p /dev/cu.usbmodem* -b 460800 \
  write_flash --flash_mode dio --flash_size 8MB \
  0x0     firmware/launcher/bootloader-3.1.0.bin \
  0x8000  firmware/launcher/partitions-3.1.0.bin \
  0x10000 firmware/launcher/launcher-3.1.0.bin

# 或者一次写一体包（0x0 起，含 bootloader/分区表/固件）
#   write_flash ... 0x0 firmware/launcher/launcher-3.1.0-merged.bin

# 看串口（不要带 DTR/RTS）
python tools/ai-passport/test/keycapture.py /dev/cu.usbmodem* 30
```

> 端口名按平台替换：macOS 为 `/dev/cu.usbmodem*`，Linux 为 `/dev/ttyACM*`，Windows 为 `COMx`。
> 烧写前若 `esptool` 报 `could not open port`，说明设备在休眠：按一下按键或拔插 USB，端口重新枚举后立刻重烧。

## 7. 已验证 / 未验证

已验证（真机）：启动进 Launcher、颜色正常（`TFT_INVERTION=1`）、短按一下=移动一格（不再一次跳三格）、上键短按不误退出、长按上键 ~0.8 s 退出菜单并画进度圈、退出后上/下键依旧正常、下键长按连续移动、键盘输入界面三键可用、主菜单 2 列平铺（SD 灰 / WUI / USB / CFG）。

未验证：Wi-Fi 连接、WebUI 及其 `/UPDATE` 上传安装（需要 2.4 GHz 路由器）、CW2017 电量读数准确性、深睡关机后按键唤醒、SD 相关功能（本机无卡槽）。烧写完串口仍会打印 `spiAttachMISO(): SPI Does not have default pins on ESP32C3!`、`sd_diskio: sdWait fail`、`gpio_set_level: gpio output gpio_num error`、`esp_core_dump_flash: Incorrect size of core dump image`，分别对应 C3 无默认 MISO、无 SD 卡、SD 代码对未定义 CS 拉电平、原厂 coredump 残留，均不影响运行。

## 8. 值得反馈给上游的两个问题

1. `boards\_New-Device-Model\platformio.ini` 用 `-D HAS_3_BUTTON=1`，但源码只判断 `HAS_3_BUTTONS`（`main.cpp:424`、`mykeyboard.cpp:391/593/760`）。按模板新建的三键板会编译通过但**键盘界面完全无响应**。
2. `src\display.cpp: loopVersions()` 的 700 ms 长按退出分支 `returnToMenu = true; check(PrevPress); goto SAIR;` 缺 `LongPress = false;`，泄漏的全局标志会让之后的按键节流失效（上键失灵、下键连跳）。
