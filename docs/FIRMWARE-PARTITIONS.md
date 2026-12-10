# AI Passport 固件分区提取报告

> **历史路径说明**：本文是移植过程记录，部分命令仍使用移植工作区的 `dump\`、`out\`、
> `p\` 等路径。它们现在对应：`dump\ai-passport-full.bin` →
> `firmware/original/ai-passport-full.bin`；`out\ai-passport-parts\` →
> `firmware/original/parts/`；`out\surprise-parts\` → `firmware/reference-surprise/parts/`；
> 工具脚本 → `tools/ai-passport/firmware/`。

对 `dump\ai-passport-full.bin`（8,388,608 B，MD5 `409ebeadb834819aaad637e55695a941`）按
`Surprise_Full.bin` 的组织方式做切分，产物在 `out\ai-passport-parts\`。
参考件 `Surprise_Full.bin` 同样切分到 `firmware\reference-surprise\parts\` 用于对照。

## 1. 参考件是什么

`Surprise_Full.bin`（839,600 B）并不是"整片 8 MB 镜像"，它的构成是：

```
0x00000..0x0FFFF   前 64 KB（bootloader + 分区表 + nvs + phy_init）
0x10000..0xBCF2F   app 镜像，正好裁剪到真实长度 774,064 B（尾部带 32 B SHA-256）
```

验证方式：用同样规则重新拼一份，得到 839,600 B、MD5 `3b9e6a6d981a71da32b7ab6dbedf4f30`，
与参考件**逐字节一致**。所以"软件分区"= bootloader + 分区表 + app 三段，数据区（nvs 之外）不带。

两份固件的分区表完全相同（MD5 都是 `7cb6f4cc6683e39710dcbaa4e76bd195`）：

| # | 标签 | 类型 | 偏移 | 大小 |
| --- | --- | --- | --- | --- |
| 0 | nvs | data/nvs | 0x009000 | 24 576 |
| 1 | phy_init | data/phy | 0x00F000 | 4 096（全 FF） |
| 2 | factory | app | 0x010000 | 8 323 072 |

## 2. 提取结果（`out\ai-passport-parts\`）

| 文件 | 大小 (B) | 写入地址 | MD5 | 说明 |
| --- | --- | --- | --- | --- |
| `00-bootloader.bin` | 21 024 | `0x0` | `f8f24547a1bfe82475cb0d7bcc29dbae` | 二级引导，镜像头 6 段校验通过 |
| `01-partition-table.bin` | 3 072 | `0x8000` | `7cb6f4cc6683e39710dcbaa4e76bd195` | 与参考件一致 |
| `02-nvs.bin` | 24 576 | `0x9000` | `5403d7cdee933835284ff3677d7ce14b` | 已用 24 510 B（配置/密钥） |
| `03-phy_init.bin` | 4 096 | `0xF000` | `6ae59e64850377ee5470c854761551ea` | 空（全 FF） |
| `04-app.bin` | 1 099 472 | `0x10000` | `681c5ffe6bb6d92796701ca9d83bcf33` | **软件主体**：FoloToy-AI-Passport |
| `05-software.bin` | 1 165 008 | `0x0` | `71a67506f3e394394fac51cb2cdffbae` | 0x0..0xFFFF + `04-app.bin`，与参考件同构 |

应用镜像信息（`04-app.bin`，esptool 校验）：

```
project : FoloToy-AI-Passport     version : 0b9e4c8-dirty
built   : Oct 11 2026 23:30:06    IDF     : v5.5.3
segments: 6     entry: 0x403802e8
checksum: 0xed (valid)    validation hash: ed8199bb… (valid)
```

覆盖区间：`0x10000..0x11C6CF`。参考件同款而是 `0x10000..0xBCF2F`，编译于 Oct 5 19:08:12。

## 3. factory 分区里 app 之外还剩什么

`factory` 有 8.3 MB，而 app 只有 1.05 MB；其后直到 8 MB 还有约 6.9 MB 非 FF 数据，**不是**
ESP 应用镜像（全片扫描只在 `0x10000` 找到一处 `0xE9` + `0xABCD5432` 镜像头）：

- `0x11C6D0..0x2E0000`：紧邻 app 之后，含 JSON 片段、MP3 帧同步等，疑似资源/缓存；
- `0x3D0000..0x6B0000`、`0x750000..0x800000`：熵 7.8~7.9 的高熵块（压缩/加密内容）。

这部分是原厂固件自带的运行期数据，不属于"软件分区"，本次没有单独切出。需要的话可以整段
导出（`0x11C6D0..0x800000`）用于分析，但那不是可刷写的固件。

## 4. 怎么用

```bash
# 只还原应用（保留当前 bootloader/分区表/NVS）
python -m esptool --chip esp32c3 -p /dev/cu.usbmodem* -b 460800 \
    write_flash 0x10000 firmware/original/parts/04-app.bin

# 还原"软件分区"三段（与参考件同构；会写 0x0..0xFFFF，含 NVS）
python -m esptool --chip esp32c3 -p /dev/cu.usbmodem* -b 460800 \
    write_flash --flash_mode dio --flash_size 8MB 0x0 firmware/original/parts/05-software.bin

# 整片回滚到出厂状态（8 MB 全量）
python -m esptool --chip esp32c3 -p /dev/cu.usbmodem* -b 460800 \
    write_flash --flash_mode dio --flash_size 8MB 0x0 firmware/original/ai-passport-full.bin
```

> `05-software.bin` 的头部 64 KB 里含 `nvs` 区，单独刷写会覆盖设备上的 NVS 配置（Wi-Fi、
> 设备密钥等）。只想把应用换回原厂、又不想动配置时用 `04-app.bin @0x10000`。

## 5. 校验

- `04-app.bin` / `00-bootloader.bin`：esptool `image-info` 报告 checksum 与 validation hash 均 `valid`。
- `05-software.bin`：`0x0..0xFFFF` 与原始 dump 头部 MD5 一致（`6c4b6e64f47272a76b91529421a4c299`），`0x10000` 起与 `04-app.bin` 逐字节相同。
- 参考件重建：`out\surprise-parts\05-software.bin` 的 MD5 与 `Surprise_Full.bin` 完全一致，证明切分规则与参考件一致。

## 6. 工具

- `tools/ai-passport/firmware/split_firmware.py` — 按分区表切分 + 生成软件镜像（本次主用）
- `tools/ai-passport/firmware/extract_software.py` — 分区级切分（`parse_image` 计算镜像真实长度）
- `tools/ai-passport/firmware/scan_images.py` — 全片扫描内嵌应用镜像/文件系统标志
- `tools/ai-passport/firmware/split_partitions.py`、`dump_flash.py`、`dump_chunks.py`、`analyze.py` — 辅助工具
