# iPad mini 2 (j85 / iOS 12.5.8) Ubuntu checkra1n 越狱指南

本文记录在 **Ubuntu 24.04 x86_64** 主机上使用官方 **`checkra1n beta 0.12.4`（Linux CLI）** 为 **iPad mini 2（Apple A7 / `j85`, iOS 12.5.8）** 执行半完美越狱（保留 iPadOS，不刷 Orchard Linux）的实测流程与踩坑总结。

---

## 1. 环境与准备

- **目标设备**：iPad mini 2（Apple A7），iOS 12.5.8
- **电量要求**：≥ 45%（不做分区缩容，纯越狱全程约 1 分钟）
- **数据线与接口**：**USB-A 转 Lightning** 线，直插主机**原生 USB-A 口**（避免 Type-C 转接头或扩展坞）
- **主机系统**：Ubuntu 24.04 LTS x86_64（Intel xHCI 控制器实测可用）

---

## 2. 在 Ubuntu 上安装 checkra1n 0.12.4 beta

官方发布页：<https://checkra.in/releases/0.12.4-beta>

Linux CLI x86_64 版本为**静态链接 ELF 可执行文件**（约 9.9 MB），无需额外安装依赖库：

```bash
mkdir -p ~/checkra1n && cd ~/checkra1n

# 从发布页提取 Linux CLI x86_64 下载链接并下载
DL_URL=$(curl -fsSL https://checkra.in/releases/0.12.4-beta \
  | grep -oE 'https://assets\.checkra\.in/downloads/linux/cli/x86_64/[^"'\''<> ]+/checkra1n' \
  | head -n 1)
curl -fsSL -o ~/checkra1n/checkra1n "$DL_URL"
chmod +x ~/checkra1n/checkra1n

# 验证版本与帮助信息
~/checkra1n/checkra1n --help
```

创建辅助启动脚本 `~/checkra1n/run-checkra1n.sh`（自动停用会抢占 USB 的服务，并开启旧版 USB 枚举方案）：

```bash
cat > ~/checkra1n/run-checkra1n.sh << 'SH'
#!/bin/sh
set -e
BUSY=0
if [ "${1:-}" = "--busy-cpu" ]; then
    BUSY=1
    shift
fi

sudo systemctl stop ModemManager 2>/dev/null || true
killall gvfs-gphoto2-volume-monitor gvfsd-gphoto2 gvfs-afc-volume-monitor 2>/dev/null || true
sudo modprobe -r apple_mfi_fastcharge 2>/dev/null || true
echo Y | sudo tee /sys/module/usbcore/parameters/old_scheme_first >/dev/null 2>&1 || true

PIDS=""
cleanup() {
    for p in $PIDS; do
        kill "$p" 2>/dev/null || true
    done
    wait 2>/dev/null || true
}
trap cleanup EXIT INT TERM

if [ "$BUSY" -eq 1 ]; then
    NC=$(nproc 2>/dev/null || echo 2)
    NLOAD=$((NC - 1))
    [ "$NLOAD" -lt 1 ] && NLOAD=1
    echo "[run-checkra1n] starting $NLOAD busy-cpu worker(s)"
    i=0
    while [ "$i" -lt "$NLOAD" ]; do
        (while :; do :; done) &
        PIDS="$PIDS $!"
        i=$((i + 1))
    done
fi

echo "[run-checkra1n] launching checkra1n -c $*"
sudo "$HOME/checkra1n/checkra1n" -c "$@"
SH
chmod +x ~/checkra1n/run-checkra1n.sh
```

---

## 3. 进入 DFU 并执行越狱（免拔插实测方案）

### 3.1 手动进入 DFU 模式
1. 用 USB-A 转 Lightning 线将 iPad 直连 Ubuntu 原生 USB 口；
2. 同时按住 **电源键 + Home 键** 约 8～10 秒；
3. 黑屏后再数 2 秒，**松开电源键**，**继续按住 Home 键** 约 6～8 秒；
4. 确认屏幕保持**全黑**，且终端 `lsusb` 显示：
   ```text
   05ac:1227 Apple, Inc. Mobile Device (DFU Mode)
   ```

### 3.2 运行越狱
**不要加 `--busy-cpu`**，直接运行（不要设太短的 `timeout`，如需超时限制请设为 `≥ 180s`）：

```bash
~/checkra1n/run-checkra1n.sh -v
```

免拔插成功时的关键日志特征：
```text
Deterministic approach was successful!
Entered initial checkm8 state after 0 steps, issuing DFU abort..
Checkmate!
Entered download mode
Booting...
Setting bootargs to: rootdev=md0
All Done
```

随后 `lsusb` 会重新出现 `05ac:12ab Apple, Inc. iPad`，设备启动进入 iPadOS 桌面。

---

## 4. A7 + Linux xHCI 实测踩坑与排错

| 现象 / 报错 | 原因 | 处理方式 |
| --- | --- | --- |
| `--busy-cpu` 下进入 `Checkm8 Trigger stage` 后报 `Timed out in state 1 ... (error code: -31)` | 满载 CPU（如 7 核忙等）反而可能拖慢 Trigger 阶段的 USB 回调时序 | **去掉 `--busy-cpu`**，配合 `usbcore.old_scheme_first=Y` 直接重试 |
| 重试时在 `Preparation stage` 立刻报 `Sanity check transfer failed ... (error code: -26)` / `(error code: -21)` | 上一次 `DFU abort` 把 DFU BootROM 状态留脏了 | 长按 **电源键 + Home 键** 重新进入一次**干净的 DFU** 再跑 |
| 日志停在 `Setting bootargs to: rootdev=md0` 后被 `Terminated` | 外层 `timeout`（如 65s）设得太短，在等待设备开机回连阶段提前杀掉了进程 | 不加 `timeout` 或设为 `≥ 180s`，一直等到打印 `All Done` |
| 不同主板 USB 控制器在 `Right before trigger` 仍反复报 `-31` | A7 在部分 Linux xHCI 上对 USB 复位时序较敏感 | 重新进干净 DFU 后重跑，在出现 `Setting up the exploit` / `Right before trigger` 时**1 秒内快速拔插一次 Lightning 线**（兜底方案） |
| 报 `-31` 后未退出旧进程直接重连，出现 `DFUSyncUpload FAILED: -1`，打印 `Checkmate!` 后又循环回到 `Exploiting` | `checkra1n -c` 失败后不会自动退出，旧进程继续接管重连设备会导致状态错乱 | 每次失败**必须先按 `Ctrl+C` 彻底退出旧进程**，再重进干净 DFU 并重新启动脚本 |
| `dmesg` 频繁出现 `apple-mfi-fastcharge ... USBDEVFS_CONTROL failed ... ret -110` / `-71` | 内核快充驱动 `apple_mfi_fastcharge` 及 `gvfs-afc-volume-monitor` 抢占 Apple USB 设备重枚举 | 启动前卸载快充驱动（`sudo modprobe -r apple_mfi_fastcharge`）并停用 `gvfs-afc-volume-monitor`（已集成进 `run-checkra1n.sh`） |

> 提示：如果目标是给 iPad mini 2 刷入 **Orchard Linux (Minimal Alpine)**，无需先跑 `checkra1n`，直接使用 [SETUP.md](./SETUP.md) 中的 `orchard launch --ibss` 即可。

---

## 5. 越狱后必做事项

1. **安装 Cydia**：解锁进入 iPad 桌面（等 20～30 秒），连上 Wi-Fi，打开 **`checkra1n`** 图标 → **`Cydia`** → **`Install Cydia`**。
2. **首次打开 Cydia 升级核心组件**：弹窗提示 `Essential Upgrades` 时选择完整升级。
3. **修复 iOS 12 SSL/TLS 证书过期（如刷源报错）**：用 Safari 访问 Let's Encrypt 官方根证书：
   ```text
   https://letsencrypt.org/certs/isrgrootx1.der
   ```
   安装描述文件后，前往 **设置 → 通用 → 关于本机 → 证书信任设置** 中开启信任。
4. **（可选）安装 OpenSSH 并改密码**：在 Cydia 安装 `OpenSSH` 后立即通过 `passwd` 修改默认密码（`alpine`）。
5. **半完美越狱重启说明**：只要不关机/重启，越狱状态一直有效；如果设备重启了，再次插上 Ubuntu 进 DFU 运行一次 `~/checkra1n/run-checkra1n.sh -v` 即可恢复，已装插件与数据不会丢失。
