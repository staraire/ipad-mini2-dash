# iPad mini 2 (`j85`) 全自动刷机与恢复 AI 执行手册

> **用途**：下次需要重刷或新刷一台 **iPad mini 2 Wi-Fi (`j85` / `iPad4,4`, Apple A7, 32 GB)** 时，直接让 AI 按本手册逐阶段执行即可。**用户全程只需要在提示时按进 DFU 模式**，其余环境检查、代理隧道、体检、刷机、冷启动验收、Wi-Fi 与 `tmpfs`/`zram` 加固、监控屏部署全部由 AI 远程完成。

> **安全规范**：本手册使用 `<PLACEHOLDER>` 代替所有密码。执行时向用户索取或读取本地凭据，**严禁将任何密码写入 Git 仓库或笔记**。

---

## 0. 角色分工 & DFU 按法

| 角色 | 职责 |
| :--- | :--- |
| **用户** | 1) 将 iPad 用 **USB-A 转 Lightning** 线直插 Ubuntu 引导机；2) 仅在 AI 明确提示时按进 **DFU 模式**；3) 阶段 4 目视确认横屏方向与触控对齐 |
| **AI** | 通过 SSH 控制 Ubuntu 引导机（如 ThinkPad L390 Live USB）与 iPad，完成阶段 0～5 全部命令与验收门禁 |

### 标准 DFU 按法（AI 每次提示时原样发给用户）
1. 保持 USB-A 线直连 Ubuntu 引导机；
2. **同时按住 Home 键 + 电源键** 约 8～10 秒；
3. 屏幕全黑后再默数 2 秒，**松开电源键**，**继续按住 Home 键** 约 8 秒后松手；
4. 屏幕保持**全黑**即为进入成功（AI 用 `lsusb | grep -i apple` 确认出现 `05ac:1227`）。

> 若上一轮漏洞失败后提示 `Sanity check transfer failed (6e)`，说明停在“脏 DFU”中，按上面步骤**强制重启再重进一次全新 DFU**即可。

---

## 1. 环境与网络前置检查（AI 执行）

需要从用户获取的变量：
- `<L390_IP>`：Ubuntu 引导机局域网 IP（如 `192.168.66.215`），用户 `ubuntu`
- `<IPAD_PASSWORD>`：要设置的 iPad `tablet` 账户密码
- `<WIFI_SSID>` / `<WIFI_PASSWORD>`：目标 Wi-Fi
- `<WIN_PROXY_PORT>`：Windows 主力机本地 HTTP 代理端口（如有）

### 1.1 检查 SSH 与 Windows 本地代理端口（Windows 端）
```powershell
ssh -o ConnectTimeout=5 -o StrictHostKeyChecking=no -o UserKnownHostsFile=NUL ubuntu@<L390_IP> "echo SSH_OK"
Get-ItemProperty -Path 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings' | Select-Object ProxyEnable, ProxyServer
```
> 若 Ubuntu 引导机直连 GitHub 超时，后续所有需要联网的 `orchard` 命令统一加上 SSH 反向代理隧道：
> `-R 17897:127.0.0.1:<WIN_PROXY_PORT>` 并设置环境变量 `HTTPS_PROXY=http://127.0.0.1:17897 HTTP_PROXY=http://127.0.0.1:17897 ALL_PROXY=http://127.0.0.1:17897`。

### 1.2 准备 Ubuntu 引导机 USB 环境（AI 执行）
```bash
sudo systemctl stop ModemManager 2>/dev/null || true
sudo systemctl disable ModemManager 2>/dev/null || true
killall gvfs-gphoto2-volume-monitor gvfsd-gphoto2 2>/dev/null || true
sudo systemctl start usbmuxd.socket usbmuxd 2>/dev/null || true
ls -la ~/orchard-offline/orchard
lsusb | grep -i apple || echo 'No Apple USB'
```
> **关键注意点**：
> - **停掉** `ModemManager` 与 `gvfs-gphoto2-volume-monitor`（会抢占 DFU/恢复模式 USB 口）；
> - **保持 `usbmuxd` 运行**（`orchard install` 的恢复 ramdisk 阶段必须通过 `/var/run/usbmuxd` 通信）。

> 若需实时围观安装进度，可提示用户在 Ubuntu 桌面另开终端执行：
> `tail -f ~/orchard-offline/install.log`

---

## 2. 可选救砖 + 阶段 0：闪存 5 点只读体检

### 2.1 若设备卡在恢复模式 / `m1n1` 报 `No GPT` / `I/O error`（按需）
仅在**用户明确确认可清空机内数据**后，执行官方签名 `iPadOS 12.5.8 (16H88)` 完整恢复以重建 GPT 与 FTL：

```bash
sudo apt-get update -qq && sudo apt-get install -y idevicerestore usbmuxd
mkdir -p ~/ipsw
curl -fL -C - -o ~/ipsw/iPad_64bit_12.5.8_16H88_Restore.ipsw \
  "https://updates.cdn-apple.com/2026WinterFCS/fullrestores/047-28446/9ED122D9-755C-403E-B95E-7C36998B9838/iPad_64bit_12.5.8_16H88_Restore.ipsw"
echo "8d0c6a232e720246d8b699bfe2240833560221e8a4bf10fcb707b73be412b5f3  $HOME/ipsw/iPad_64bit_12.5.8_16H88_Restore.ipsw" | sha256sum -c -
sudo systemctl start usbmuxd
sudo idevicerestore -e -y -P ~/ipsw/iPad_64bit_12.5.8_16H88_Restore.ipsw 2>&1 | tee ~/ipsw/restore.log
```
> 恢复完成后等待进度条跑完进入 `Hello` 界面，让用户**正常重启一次 iPadOS** 确认稳定。

### 2.2 阶段 0：只读 5 点闪存体检（必做门禁）
**提示用户进入 DFU 模式**，确认 `lsusb` 出现 `05ac:1227` 后执行：

```bash
# 若 ~/.cache/orchard/recipes/.../hardware-check 已有构建产物，直接用 --no-build 秒启
cat <<'EOF' > /tmp/stage0.sh
#!/bin/sh
echo "=== PARTITIONS ==="
cat /proc/partitions
echo "=== BATTERY ==="
cat /sys/class/power_supply/battery/capacity /sys/class/power_supply/battery/voltage_now /sys/class/power_supply/battery/status 2>/dev/null
echo "=== 5-POINT 4K READ TEST ==="
D=/dev/asp0n1
for B in 0 1 256 3906250 7812499; do
  echo "--- block $B ---"
  if [ "$B" = "1" ]; then
    dd if="$D" bs=4096 skip="$B" count=1 2>/tmp/dd.err | head -c 32 | hexdump -C
    cat /tmp/dd.err
  else
    dd if="$D" of=/dev/null bs=4096 skip="$B" count=1 2>&1 || break
  fi
done
echo "=== DMESG STORAGE ==="
dmesg | grep -Ei "apple-asp|RTKit|I/O error|I/O stuck|timeout" | tail -n 25
EOF

~/orchard-offline/orchard run --ibss --no-build --timeout 45 ~/.cache/orchard/recipes/*/examples/hardware-check
~/orchard-offline/orchard exec -- sh -c "$(cat /tmp/stage0.sh)" 2>&1 || sudo ~/orchard-offline/orchard exec -- sh -c "$(cat /tmp/stage0.sh)"
```

**验收门禁**：
- ✅ 全部 5 个 4K 块（`0 / 1 / 256 / 3906250 / 7812499`）均读取成功；
- ✅ `block 1` 头部显示 `EFI PART`；
- ✅ `dmesg` **无** `I/O error`、`RTKit crashed`、`I/O stuck`（刚从 DFU 切换后的少数 `Push_AbortSkip` 属正常日志）。
- ❌ 若任意块报 `I/O error` 或 `RTKit crashed`：**立即停止内置安装**，改为官方恢复或直接走 §7 USB `--disk` 模式。

---

## 3. 阶段 1：安装原版 Minimal Alpine（`--busy-cpu` 免拔插线）

1. 若当前停在 `hardware-check` RAM Linux，先退出：
   ```bash
   sudo ~/orchard-offline/orchard exec -- reboot -f 2>/dev/null || true
   ```
2. 固定使用 **`--split 10`**（`22 GB iPadOS + 10 GB Alpine`，官方 Minimal Alpine 仅需 4 GB，10 GB 最稳）与 **`--busy-cpu`**（消除 A7 在 Linux 上的 `checkra1n` 时序抖动，**无需用户手动拔插 Lightning 线**）：
   ```powershell
   ssh -o ConnectTimeout=5 -o StrictHostKeyChecking=no -o UserKnownHostsFile=NUL -R 17897:127.0.0.1:<WIN_PROXY_PORT> ubuntu@<L390_IP> "killall gvfs-gphoto2-volume-monitor gvfsd-gphoto2 2>/dev/null || true; sudo systemctl start usbmuxd.socket usbmuxd 2>/dev/null || true; printf '<IPAD_PASSWORD>\n' > ~/orchard-offline/pw.txt && chmod 600 ~/orchard-offline/pw.txt; HTTPS_PROXY=http://127.0.0.1:17897 HTTP_PROXY=http://127.0.0.1:17897 ALL_PROXY=http://127.0.0.1:17897 ~/orchard-offline/orchard install alpine --split 10 --ramdisk --ios 12.5.8 --ssh --yes --remove-snapshot --busy-cpu --password-file ~/orchard-offline/pw.txt --log ~/orchard-offline/install.log"
   ```
3. **提示用户进入第 1 次 DFU**（用于 APFS 缩容）；缩容完成后安装器会提示 **第 2 次 DFU**（用于写入 Alpine，约 38 秒写完自动启动）。
   - 若提示 `can spare 0 GB`：存在第二个 APFS 快照，重新执行同一条命令即可自动删掉第二个快照。
   - 若提示 `Sanity check transfer failed (6e)`：设备处于脏 DFU，让用户强制重启并重进全新 DFU。
4. 安装完成后清理临时密码与旧主机指纹，并验收：
   ```bash
   rm -f ~/orchard-offline/pw.txt
   ssh-keygen -f ~/.cache/orchard/private/ssh/known_hosts -R orchard-89113f8627b7 2>/dev/null || true
   ssh -o StrictHostKeyChecking=no ipad 'uname -a; cat /proc/partitions; df -h / /boot; free -m; dmesg | grep -Ei "I/O error|RTKit crashed|EXT4-fs error" || echo ZERO_STORAGE_ERRORS'
   ```

---

## 4. 阶段 2：冷启动验收（必做门禁）

> **Alpine `doas` 注意**：非交互 SSH 直接 `echo pw | doas` 会报 `a tty is required`，必须使用 `python3` 的 `pty.fork()`。

1. 在 iPad 上执行 `sync && poweroff` 安全关机（通过 `ssh ipad 'python3 -'`）：
   ```python
   import os, pty, select, time
   pid, fd = pty.fork()
   if pid == 0:
       os.execvp("doas", ["doas", "sh", "-c", "sync && poweroff"])
   buf, sent, t0 = b"", False, time.time()
   while time.time() - t0 < 5:
       r, _, _ = select.select([fd], [], [], 0.3)
       if r:
           try:
               d = os.read(fd, 4096)
               if not d: break
               buf += d
           except OSError:
               break
       if not sent and (b"password" in buf.lower() or time.time() - t0 > 0.6):
           os.write(fd, b"<IPAD_PASSWORD>\n")
           sent = True
   ```
2. 在 Ubuntu 端启动 `orchard launch --ibss`（带反向代理隧道）：
   ```powershell
   ssh -o ConnectTimeout=5 -o StrictHostKeyChecking=no -o UserKnownHostsFile=NUL -R 17897:127.0.0.1:<WIN_PROXY_PORT> ubuntu@<L390_IP> "HTTPS_PROXY=http://127.0.0.1:17897 HTTP_PROXY=http://127.0.0.1:17897 ALL_PROXY=http://127.0.0.1:17897 ~/orchard-offline/orchard launch --ibss --log ~/orchard-offline/launch.log"
   ```
3. **提示用户进入 DFU**；冷启动后不需要 `checkra1n` 也不需要拔插线，`m1n1` 应直接识别 GPT 并启动 Alpine。
4. 等待 15 秒后验收：
   ```bash
   ssh -o StrictHostKeyChecking=no ipad 'uptime; dmesg | grep -Ei "I/O error|RTKit crashed|EXT4-fs error" || echo ZERO_STORAGE_ERRORS'
   ```
   > 说明：冷启动 `13s` 左右偶发短暂 `I/O stuck` 属 A7 存储队列初始化停顿，只要随后正常 remount rw 且 **0 `RTKit crashed` / 0 `I/O error` / 0 `EXT4-fs error`** 即为通过。

---

## 5. 阶段 3：网络 + 24/7 内存/闪存加固（AI 一次完成）

在 iPad 上执行（提权部分同样走 `pty.fork()` 调 `doas`）：
1. **Windows 免密 SSH 公钥**：将主力机 `~/.ssh/id_ed25519.pub` 追加至 `/home/tablet/.ssh/authorized_keys`（目录 `700`、文件 `600`）。
2. **DNS**：写入 `/etc/resolv.conf`：
   ```text
   nameserver 223.5.5.5
   nameserver 114.114.114.114
   ```
3. **Wi-Fi 自启服务**：将本仓库 `openrc/orchard-a7-wifi` 写入 `/etc/init.d/orchard-a7-wifi`（LF 换行、`chmod +x`、`rc-update add orchard-a7-wifi default`），并连接网络：
   ```sh
   /usr/lib/orchard/a7-wifi-start
   rc-service iwd start
   iwctl station wlan0 scan
   iwctl --passphrase '<WIFI_PASSWORD>' station wlan0 connect '<WIFI_SSID>'
   iwctl station wlan0 show
   ```
4. **最小化 NAND 写入（`/etc/fstab`）**：
   - 将 `/`（`ext4`）挂载参数由 `relatime` 改为 **`noatime`**（**保留 ext4 journal**）；
   - 添加两行 `tmpfs`：
     ```fstab
     tmpfs /tmp     tmpfs nosuid,nodev,mode=1777,size=64M 0 0
     tmpfs /var/log tmpfs nosuid,nodev,mode=0755,size=16M 0 0
     ```
   - 立即生效：`mount -o remount,noatime / && mount /tmp && mount /var/log`。
5. **`zram` 交换（`256 MiB`，优先 `lz4`，`vm.swappiness=100`）**：
   - 写入 `/etc/init.d/zram-swap`（`disksize=268435456`、`comp_algorithm=lz4`、`mkswap`、`swapon -p 100 /dev/zram0`、`sysctl -w vm.swappiness=100`）；
   - `chmod +x`、`rc-update add zram-swap default`、`rc-service zram-swap restart`。
6. **验收**：
   - 从 Windows 直接验证 `ssh -o BatchMode=yes tablet@<IPAD_IP> "hostname; mount | grep ' / '"`；
   - 确认 `df -h / /boot /tmp /var/log`（`/tmp 64M`、`/var/log 16M`）、`free -m`（约 `61 MB used / 835 MB available`）、`/proc/swaps`（`zram0 256M prio 100`）、`dmesg` **`ZERO_STORAGE_ERRORS`**。

---

## 6. 阶段 4：安装 PyQt6 依赖 & 部署监控屏

> 仅安装必需运行包，**不安装 `gcc`/`cmake`** 以减少闪存写入。

1. 走清华源安装依赖（跳过超时源）：
   ```sh
   doas /sbin/apk add --no-cache --repositories-file /dev/null \
     -X https://mirrors.tuna.tsinghua.edu.cn/alpine/v3.24/main \
     -X https://mirrors.tuna.tsinghua.edu.cn/alpine/v3.24/community \
     py3-qt6 qt6-qtsvg py3-qtawesome font-wqy-zenhei font-dejavu
   ```
2. Windows 本地一键部署：
   ```powershell
   .\scripts\deploy.ps1 -HostName <IPAD_IP> -User tablet -UpdateServices
   ```
3. 停用默认虚拟键盘 `orchard-keyboard`（`rc-service orchard-keyboard stop && rc-update del orchard-keyboard default`），启动 `ipad-dash`。
4. **请用户目视验收**：横屏方向（Home 键在左 = `QGraphicsView.rotate(-90)`）与右上角 `⚙` 设置按钮触控是否精准对齐。

---

## 7. 阶段 5：限充实测与底线预案

1. 先**不开限充**稳定运行一段时间，确认 `dmesg` 无存储报错；
2. 开启 `/etc/init.d/battery-limit`（`70%` 恢复 → `80%` 停充），**实测验证**：
   - 到 80% 确实停止充电；
   - 掉到 70% 确实自动恢复充电；
   - 长期亮屏机身温度 `< 35°C`。
3. **禁用系统自动 `suspend` 休眠**（仅通过背光开关实现夜间息屏），防止 A7 休眠唤醒期触发存储写入异常。
4. **底线预案**：若内置 NAND 日后再次出现 `ANS1 RTKit crashed`，停止使用内置分区作 Linux 根盘，改用 Orchard 官方 USB 镜像模式：
   ```bash
   orchard install alpine --disk j85-alpine.img --ibss
   orchard launch --disk j85-alpine.img --ibss
   ```

---

## 8. 异常断电后无法启动的无损救援流程（免重刷 iOS）

如果 iPad 突然硬重启退回 iOS Hello 页，且 `orchard launch --ibss` 和 `hardware-check` 均在启动后数秒内复位回 iPadOS，**先不要重刷 iOS**，按以下顺序无损恢复（2026-12-30 实测验证）：

1. 在 Ubuntu 引导机进入 DFU 后启动极简纯内存 `minimal-boot`（不加载外设模块，不挂载内置闪存）：
   ```bash
   ORCHARD_MIN_FREE_GB=1 ~/orchard-offline/orchard run --ibss --timeout 90 \
     ~/.cache/orchard/recipes/*/examples/minimal-boot
   ```
2. 通过 `/dev/ttyACM0` 将与当前内核版本匹配的 `asp.ko`（`kernel-published-apple-4k/.../drivers/block/asp.ko`）传至 `/tmp/asp.ko` 并单独加载：
   ```sh
   insmod /tmp/asp.ko
   cat /proc/partitions   # 确认看到 asp0n1: p1 p2 p3
   ```
   `RTKit` 会自动执行 `Band_BlankCheckPushWalkers` / `Push_AbortSkip` 清理异常断电残留的脏区块；随后可用只读无日志回放模式确认分区完好：
   ```sh
   mount -o ro,noload /dev/asp0n1p3 /tmp/p3 && ls -la /tmp/p3/opt/ipad-dash && umount /tmp/p3
   ```
3. 让 iPad 再次进入 DFU 模式，直接执行 `~/orchard-offline/orchard launch --ibss` 即可无损拉起机内 Alpine Linux。

### 24/7 长期稳定性加固与崩溃捕获
- **夜间低亮（默认 `18:00–07:00` 保持 `20%`）**：避免冬季低温下电池内阻升高，同时避免 `brightness=0` 背光归零切换；手动点击「立即息屏」时使用 `bl_power=4`，且 `apply_backlight()` 仅在数值变化时写一次 sysfs。
- **零闪存损耗内核日志捕获**：Windows 常驻上位机 `scripts/ipad_host_agent.py` 通过 SSH 持续读取 `cat /dev/kmsg`，按天实时落盘到 `logs/kmsg-YYYY-MM-DD.log`（自带内核毫秒时间戳与断线/重启标记），iPad 端零额外磁盘写入。
- **固定已验证版本**：日常尽量正常执行 `poweroff` 而非强制按键进 DFU，并保留 `ext4 journal` + `noatime` + `tmpfs`（`/tmp`、`/var/log`）。
