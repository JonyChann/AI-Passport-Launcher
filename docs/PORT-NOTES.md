# 移植笔记：M5 Launcher 3.1.0 → AI Passport

> **历史记录**：这是移植期间 Windows 沙箱的构建笔记，其中 `port/...`、`p/`、
> `tools/pio.cmd` 等路径保留原样仅供参考。整合后的仓库不需要这些沙箱补丁：板级文件在
> `boards/ai-passport/`，历史补丁在 `tools/ai-passport/patches/`，构建直接在仓库根执行
> `pio run -e ai-passport`。

上游：`bmorcelli/M5Stick-Launcher` tag `3.1.0`（`port/upstream/launcher-3.1.0.zip` 是同一份 release 源码包）。
平台：pioarduino `platform-espressif32` **61.04.00**（Arduino core 4.x），框架库
`framework-arduinoespressif32-libs` 用 bmorcelli 的
`launcher_v4_esp32-arduino-libs-20261201-132518.tar.gz`。

## 1. 改动清单

新增（拷进源码树的 `boards\ai-passport\`）：

| 文件 | 作用 |
| --- | --- |
| `platformio.ini` | chip=esp32c3、分区表、`HAS_3_BUTTONS`、`MAIN_MENU_GRID`、`DISABLE_OTA`、LOVYAN 引脚、`TFT_INVERTION=1`、`lib_ignore` |
| `interface.cpp` | 三键 ADC 输入、`_setBrightness`、CW2017 电量、C3 深睡关机、安全网 |
| `lovyan_compat.h` | LovyanGFX 面板/总线宏兼容层 |
| `partitions.csv` | nvs 0x9000/0x5000、otadata 0xE000/0x2000、app0 0x10000/0x280000、coredump 0x290000/0x10000 |

改上游 4 个文件（见 `patches\`，从 3.1.0 源码根目录 `git apply -p1`）：

| 补丁 | 文件 | 内容 |
| --- | --- | --- |
| `01-platformio.patch` | `platformio.ini` | `default_envs` 登记 `ai-passport`（注释状态）。沙箱里另用环境变量覆盖 `PLATFORMIO_CORE_DIR` 等目录，**不进补丁**——补丁保持上游原样，任何人都能干净应用 |
| `02-display-longpress-leak.patch` | `src/display.cpp` | 主菜单窄屏改 2 列（`MAIN_MENU_GRID`）；`loopVersions()` 长按退出分支补 `LongPress = false` |
| `03-check-submodules.patch` | `support_files/check_submodules.py` | 不再执行 `git submodule`，改为校验 `lib\` 下已存在的库 |
| `04-ci-matrix.patch` | `.github/workflows/main.yml` | 追加（注释状态）`ai-passport` 环境 |

## 2. 构建环境（Windows 沙箱内）

```powershell
# 1) 用官方源码包 + 板级文件 + 补丁，生成可构建的源码树
powershell -ExecutionPolicy Bypass -File .\port\apply-port.ps1
#    -> <parent-of-repo>\build\launcher-3.1.0\Launcher-3.1.0

# 2) 构建
platformio run -e ai-passport -d <上面输出的目录>
```

`tools/build/pio.cmd`（沙箱专用包装）做了四件事，缺一不可：

1. `PYTHONPATH=tools\pysite;tools\pio` —— `pysite\sitecustomize.py` 是**关键补丁**：Python 的
   `tempfile.mkdtemp()` 用 `mode=0o700` 在 Windows 上写入只允许登录用户 SID 的 DACL，沙箱进程
   用受限令牌运行，于是自己刚建的临时目录自己都读不了（`pip` 会直接死在
   `PermissionError: ... pip-unpack-xxxx`）。该补丁改用默认权限建临时目录/文件。
2. `PLATFORMIO_CORE_DIR=<ws>\p` —— 核心目录必须留在工作区内。
3. `TMP/TEMP=tools\tmp` —— 同上。
4. `http.sslBackend=openssl` + 代理 `127.0.0.1:7890` —— 沙箱里 schannel 拿不到凭据。

这四项只服务于本机的沙箱环境，**都不在 `port/patches/` 里**：补丁保持上游原样，任何人在干净
3.1.0 树上都能 `git apply` 成功。本机另外把 `build_cache_dir` / `cache_dir` / `core_dir` 指到了
工作区内的短路径（`p\`、`c31\`、`bc31\`），换一台机器构建时保持上游默认（`.pio/...`）即可。

另外两处为绕开 Windows 长路径（`pkg-installing-*` 解包失败）：

- `p\platforms\espressif32\builder\scripts\libs_pioarduino.py` 的 `core_dir()` / `cache_dir()`
  被改成指向短路径（`p`、`bc31`）；
- `p\penv` 用 `uv` 装了 Python **3.13**（系统 3.14 与 PIO Core 6.2 不兼容）。

`lib\` 里的库是手工下载的（沙箱内 `git submodule` / `git clone` 不可用），PlatformIO 会把没有
`.piopm` 的目录当成“未登记库”跳过，所以每个库目录下补了一个 `.piopm`。

## 3. 产物与烧写

```powershell
# 构建后产物（已收进 firmware/launcher/）
<tree>\.pio\build\ai-passport\bootloader.bin
<tree>\.pio\build\ai-passport\partitions.bin
<tree>\.pio\build\ai-passport\firmware.bin
```

```powershell
python -m esptool --chip esp32c3 -p COM8 -b 460800 write-flash `
  --flash-mode dio --flash-size 8MB `
  0x0     firmware\launcher\bootloader-3.1.0.bin `
  0x8000  firmware\launcher\partitions-3.1.0.bin `
  0x10000 firmware\launcher\launcher-3.1.0.bin
```

C3 的原生 USB-Serial-JTAG 会随芯片休眠一起消失（`HARDWARE\DEVICEMAP\SERIALCOMM` 里直接没有
COM 口），烧写前先按一下设备按键唤醒，必要时拔插 USB。

## 4. 输入实现要点

3.1.0 的权威按键契约在 `src\hal\inputs\buttons.cpp` 的 `hal_buttons_poll_3()`：

- 每次按下先吞 **200 ms**（`if (launcherMillis() - tm < 200 && !LongPress) return;`），防止一次物
  理按压被当成多次；
- `LongPress` 为真时**不再节流**（长按要连续生效）；
- 每个轮询周期把 `PrevPress / NextPress / SelPress` **赋成当前电平**（松开自动清零），
  `EscPress = prev && next`；`AnyKeyPress` 由 HAL 维护。

`boards\ai-passport\interface.cpp` 的 `InputHandler()` 与这套语义逐行对齐：5 次 ADC 采样取众数
（`k[4]==k[3]==k[2]` 判定稳定，`k[4]==KEY_NONE` 立即判松开），再按上面的节流规则赋值。

早期版本的两个坑（已废弃）：

- 自己实现 250 ms 重复发射 → 与 HAL 的节流叠加，按键“粘住”；
- `emitKey(KEY_UP)` 里顺手置 `EscPress = true` → 短按上键直接返回（`EscPress` 的语义是离开当前页）。

## 5. 上游 bug：`LongPress` 泄漏

`src\display.cpp` 的 `loopVersions()`（版本列表页）700 ms 长按退出分支：

```cpp
if (launcherMillis() - LongPressTmp > 700) {
    returnToMenu = true;
    check(PrevPress);
    goto SAIR;
}
```

缺 `LongPress = false;`（对比 `display.cpp:1395` 的主菜单分支是有复位的）。泄漏之后：

- 节流条件 `!LongPress` 永假 → 按住下键每个轮询都触发，一次按压连跳好几格；
- `LongPressTmp` 陈旧，上键永远进不了短按分支 → “长按上键返回不成功后上键失灵”。

已在 `02-display-longpress-leak.patch` 修复，并在 `interface.cpp` 加了安全网：按键已松开
（`KEY_NONE`）而 `LongPress` 仍为真超过 300 ms 时强制复位。

## 6. 串口噪声（无害，可忽略）

```
spiAttachMISO(): SPI Does not have default pins on ESP32C3!
sd_diskio: sdWait fail              # 无 SD 槽，SD 探测超时
gpio_set_level: gpio output gpio_num error
esp_core_dump_flash: Incorrect size of core dump image
```

## 7. 已知限制

- 主菜单去掉「OTA 在线安装」入口（`-DDISABLE_OTA=1`）：`src\main.cpp:496` 与
  `src\onlineLauncher.cpp` 的 `ota_function` 被屏蔽；**WebUI 的 `/UPDATE` 网页上传安装不受影响**
  （`src\webInterface.cpp:2153 registerTopHandler("/UPDATE", ...)` + `src\idf\idf_update.h`），
  `otadata` 分区保留。
- `DISABLE_SDCARD_ICON=1`：界面隐藏 SD 入口（本机无卡槽），但 SD 相关代码仍在。
- 240 px 宽的主菜单用 2 列（3 列时图标文字挤在一起）。
