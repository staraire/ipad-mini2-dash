# iPad mini 2 (j85) Orchard Linux 刷机与部署完整指南

> **让 AI 全程引导刷机（你只需按进 DFU）**：请直接使用 [AI_RUNBOOK.md](./AI_RUNBOOK.md)，内含阶段 0～5 完整可执行命令、验收门禁、`--busy-cpu` 免拔插线、`usbmuxd`/`gvfs` 注意点、SSH 反向代理隧道及 `tmpfs`/`zram` 加固步骤。

本文记录从零开始把一台 **iPad mini 2 Wi-Fi (`j85` / `iPad4,4`, Apple A7)** 刷入 **Orchard Linux (Minimal Alpine)** 并部署本仓库监控屏的完整步骤与踩坑总结。

---

## 1. 准备工作

- **目标设备**：iPad mini 2 Wi-Fi（32 GB 版本实测，16 GB 亦可；建议电量 ≥ 50%）
- **数据线**：**USB-A 转 Lightning** 线（直插电脑原生 USB 口，避免使用 Type-C 线或扩展坞）
- **Linux 引导主机**：Mac 或运行 Linux 的电脑（Windows 下可用 **Rufus** 制作 **Ubuntu 24.04 LTS Desktop** 启动盘，U 盘建议 ≥ 16 GB，**持久分区**设为 `16 GB`）
  - 笔记本 BIOS 设置（以 ThinkPad 为例）：
    - `Startup → UEFI/Legacy Boot` 设为 `Both` + `UEFI First`
    - `Security → Secure Boot` 设为 `Disabled`
  - 从 U 盘启动后选择 **Try Ubuntu**（不要安装到电脑硬盘）

---

## 2. 在 Ubuntu 主机准备 Orchard 环境

连上网后打开终端，安装 Orchard 工具：

```bash
sudo apt update && sudo apt install -y curl
curl -fsSL https://github.com/OrchardLinux/tools/releases/latest/download/install.sh | sh
```

*(也可以提前将 `Orchard-linux-x86_64.tar.gz` 放入 U 盘 `orchard-offline/` 目录，进 Ubuntu 后复制到 `~/` 解压运行。)*

配置 USB 权限并停用会抢占 USB 的 `ModemManager`：

```bash
orchard setup usb
sudo systemctl stop ModemManager
sudo systemctl disable ModemManager
orchard doctor
```

---

## 3. 进入 DFU 模式并安装 Minimal Alpine

> 为什么选择 **Minimal Alpine** 而不是 **Omarchy A**？  
> `orchard board j85` 显示 **`GPU desktop: missing`**，且设备仅 `952 MB` 内存。Minimal Alpine 启动后仅占约 `50 MB` 内存，最适合 7×24 小时桌面监控屏。

### 3.1 手动进入 DFU 模式（iPad mini 2 带实体 Home 键）
1. 用 USB-A 线将 iPad 连接到 Ubuntu 主机；
2. 同时按住 **电源键 + Home 键** 约 8～10 秒；
3. 屏幕彻底变黑后再数 2 秒，**松开电源键**，**继续按住 Home 键** 约 6～8 秒后松开；
4. 确认屏幕保持**全黑**，且终端 `lsusb` 中出现 `05ac:1227 Apple, Inc. Mobile Device (DFU Mode)`。

### 3.2 执行双系统缩容与安装
先将你要设置的 iPad 登录密码写入临时文件：

```bash
printf '<YOUR_PASSWORD>\n' > ~/pw.txt && chmod 600 ~/pw.txt
orchard install alpine \
  --split 10 \
  --ramdisk \
  --ios 12.5.1 \
  --ssh \
  --yes \
  --remove-snapshot \
  --password-file ~/pw.txt
rm -f ~/pw.txt
```

- 过程：`checkm8` → `PongoOS` → 恢复系统 ramdisk → 缩容为 `iPadOS 22 GB · Minimal Alpine 10 GB` → 按提示再次进入 DFU → 写入 Minimal Alpine（约 1 分钟）。
- 安装完成后会自动启动 Alpine，可通过 USB 直接登录：
  ```bash
  ssh ipad
  ```
  默认用户名为 **`tablet`**。

### 3.3 常见坑：首次缩容提示 `can spare 0 GB`
部分设备存在**两个**旧系统升级留下的 APFS 快照，而 Orchard 每次运行只会删除一个快照并重启退出：
1. 若重启时出现苹果标志闪烁循环，保持插线同时按住 **电源键 + Home 键**，黑屏瞬间松开电源键、死按 Home 键 10～15 秒即可稳住并切回 DFU；
2. **重新执行一次完全相同的 `orchard install` 命令**，删掉第二个快照后即可正常释放出 20+ GB 可缩容空间并完成安装。

---

## 4. 在 iPad Alpine 中启用 Wi-Fi

Apple A7 的 BCM43241 无线芯片走 **HSIC USB** 总线，默认镜像启动后不会自动加载 `apple_a7_wlan` 驱动。

在 iPad 上先手动拉起 `wlan0`：

```sh
doas /usr/lib/orchard/a7-wifi-start
```

然后使用 `iwctl` 连接你的 Wi-Fi：

```sh
iwctl station wlan0 scan
iwctl station wlan0 get-networks
iwctl --passphrase '<WIFI_PASSWORD>' station wlan0 connect '<WIFI_SSID>'
iwctl station wlan0 show
```

确认拿到局域网 IP 后，将本仓库的 `openrc/orchard-a7-wifi` 部署到 `/etc/init.d/orchard-a7-wifi` 并设为开机自启：

```sh
doas chmod +x /etc/init.d/orchard-a7-wifi
doas rc-update add orchard-a7-wifi default
```

*(此时即可拔掉数据线，将 iPad 接入墙插充电头，并通过 Wi-Fi IP 直接 SSH 管理：`ssh tablet@<IPAD_IP>`。)*

---

## 5. 安装依赖与部署监控屏

### 5.1 配置 DNS（如 `apk` 提示 DNS 临时错误）
```sh
cat /etc/resolv.conf
# 若为空或无 nameserver，可写入公共 DNS：
printf 'nameserver 223.5.5.5\nnameserver 114.114.114.114\n' | doas tee /etc/resolv.conf
```

### 5.2 安装图形与字体依赖
```sh
doas /sbin/apk add --no-cache \
  -X https://dl-cdn.alpinelinux.org/alpine/v3.24/main \
  -X https://dl-cdn.alpinelinux.org/alpine/v3.24/community \
  py3-pillow py3-numpy font-wqy-zenhei font-dejavu
```
*(国内网络也可替换为 `https://mirrors.tuna.tsinghua.edu.cn/alpine/v3.24/...` 并加 `--repositories-file /dev/null` 跳过较慢的源。)*

### 5.3 部署本仓库文件并启用自启服务
在 Windows 主机运行（需先配置 SSH 免密公钥到 iPad）：

```powershell
.\scripts\deploy.ps1 -HostName <IPAD_IP> -User tablet -UpdateServices
```

在 iPad 上首次启用服务并停用默认虚拟键盘 `orchard-keyboard`：

```sh
doas rc-service orchard-keyboard stop
doas rc-update del orchard-keyboard default 2>/dev/null || true
doas rc-update add battery-limit default
doas rc-update add ipad-dash default
doas rc-service battery-limit start
doas rc-service ipad-dash restart
```

> 说明：
> - `battery-limit`：将硬件充电阈值设为 **70% 恢复 → 80% 停充**，适合长期插电保护电池。
> - `ipad-dash`：运行 `/opt/ipad-dash/dash.py`，日志位于 `/var/log/ipad-dash.log`。
> - Alpine 上 `doas` 非交互执行需要伪终端（`scripts/deploy.ps1` 已自动通过 Python `pty` 处理）。

---

## 6. 断电重启后如何重新进入 Alpine

受限于 `checkm8` 硬件漏洞的临时内存引导特性，iPad **彻底关机或断电重启后**会默认回到原 iPadOS。

重新进入 Alpine 的方法：
1. 用 USB-A 线将 iPad 连回 Ubuntu 启动盘电脑；
2. 终端执行：
   ```bash
   orchard launch
   ```
3. 按提示进一次 DFU 模式，即可重新启动已安装的 Minimal Alpine（Wi-Fi、电池保护、监控屏均自动启动，数据完整保留）。

---

## 7. A7 (j85) 闪存异常复盘与 24/7 加固注意点

### 7.1 2026-12-29 故障复盘
- **现象**：运行一晚后设备掉入恢复模式（`05ac:1281`），`auto-boot=true` 下 iPadOS 亮苹果标后仍退回恢复模式；`orchard launch --ibss` 在 `m1n1` 阶段报 `No GPT on this disk`。
- **实测定位**：引导 RAM Linux（`hardware-check`）后确认电池健康且满电（`99%` / `4.226 V`），但读取 `/dev/asp0n1` 第 `0 / 1` 个 4K 块均报 `Input/output error`，读取第 `256` 个 4K 块（`sector 2048`）直接触发存储协处理器崩溃：
  ```text
  apple-asp 208040000.block: RTKit crashed; unable to recover without a reboot
  apple-asp 208040000.block: I/O stuck: queue 1 tag 13 op 0, 4096 bytes at sector 2048, 1 busy tag(s)
  ```
- **修复结果**：在 Ubuntu 主机使用 `idevicerestore -e` 重刷官方签名 **`iPadOS 12.5.8 (16H88)`**，分区表重建、系统写入及校验 100% 通过，成功进入 `Hello` 界面。结论为 **32 GB NAND 物理完好，属 ANS1/FTL/分区逻辑状态异常**。

### 7.2 后续 24/7 部署必守注意点
1. **重装前先体检**：官方恢复后先正常重启 iPadOS，再用 RAM `hardware-check` 只读测试 `/dev/asp0n1` 的 `0 / 1 / 256 / 3906250 / 7812499` 号 4K 块，确认无 `I/O error` / `RTKit crashed`。
2. **装完先验冷启动**：安装原版 Minimal Alpine 后先不装业务包，执行 `sync && doas poweroff`，连续测试 2～3 次 `orchard launch --ibss` 冷启动，确认 `m1n1` 识别 GPT 稳定。
3. **最小化 NAND 写入**：
   - 根分区挂载添加 `noatime`（**保留 `ext4 journal`**，不要关闭 journal）；
   - `/etc/fstab` 将 `/tmp`（`64M`）和 `/var/log`（`16M`）挂载到 `tmpfs` 内存盘；
   - 心跳、监控历史数据放内存或远程上报，避免高频写盘；
   - 不安装用不到的编译工具（如 `gcc`/`cmake`），保持磁盘剩余空间 ≥ `20%`。
4. **内存与分区规格**：
   - `32 GB` 维持 `22 GB iPadOS + 10 GB Alpine`（官方 Minimal Alpine 推荐 `4 GB`，`10 GB` 最稳）；
   - 启用 `256 MiB` `zram`（优先 `lz4`，`vm.swappiness=100`），禁用 NAND swap。
5. **禁用系统自动休眠**：仅控制屏幕背光开关，不启用系统 `suspend`（规避 A7 休眠唤醒期存储写入风险）。
6. **70%–80% 限充实测复充**：开启后务必实测“到 80% 停充、掉到 70% 自动复充、机身温度 `< 35°C`”；正常关机或重启前先执行 `sync`。
7. **底线预案**：若日后内置 NAND 再次出现 `ANS1 RTKit crashed`，停止将其作为 Linux 根盘，改用 Orchard 官方 USB 镜像模式：
   ```bash
   orchard install alpine --disk j85-alpine.img --ibss
   orchard launch --disk j85-alpine.img --ibss
   ```

### 7.3 Linux 主机刷机排坑速查（2026-12-29 实测）
- **免手动拔插线过 `checkra1n`**：在 `orchard install` / `launch` 命令中加入 **`--busy-cpu`**，可消除 A7 (`j85`) 在 Linux xHCI 上的 `checkm8` 时序抖动，**无需手动拔插 Lightning 线**即可一次过 `checkra1n` → `PongoOS`。
- **`gvfs` 与 `usbmuxd` 配合**：刷机前停止抢占 USB 口的 `gvfs-gphoto2-volume-monitor`，但**务必保持 `usbmuxd` 运行**（进入苹果恢复 ramdisk 阶段需要 `/var/run/usbmuxd` 通信）。
- **“脏 DFU” 报错**：若日志报 `Sanity check transfer failed (6e)`，说明设备仍停在上一轮失败的 DFU 会话里；长按 Home + 电源约 10 秒强制退出并重进**全新 DFU** 即可。
- **国内网络 SSH 反向代理隧道**：Ubuntu 引导机直连 GitHub 超时时，无需在 U 盘或 iPad 装代理，直接从有代理的主力机 SSH 映射端口即可：
  ```bash
  ssh -R 17897:127.0.0.1:<本地代理端口> ubuntu@<L390_IP> \
    "HTTPS_PROXY=http://127.0.0.1:17897 HTTP_PROXY=http://127.0.0.1:17897 ~/orchard-offline/orchard install ..."
  ```
- **实时围观日志**：在 Ubuntu 桌面终端执行 `tail -f ~/orchard-offline/install.log` 即可 0 延迟看进度。

---

## 8. SSH 登录限制、多设备连接与免重刷开启密码登录

### 8.1 首次刷机（Orchard）SSH 注意事项
- Orchard 默认预装的 `/usr/sbin/dropbear` 是**裁剪版静态二进制**，编译时移除了密码认证功能（`dropbear -h` 中没有 `-s` / `-g` 参数）。即使修改 `/etc/init.d/orchard-ssh` 去掉 `-s`，服务端依然只会返回 `Authentications that can continue: publickey`。
- 首次刷机后，安装器会把**刷机机**的公钥写入 `/home/tablet/.ssh/authorized_keys`；因此务必及时做好以下之一：
  1. **备份刷机机私钥**（例如 `~/.ssh/id_ed25519` 或 `id_rsa`）；
  2. **提前追加备用机公钥**到 `/home/tablet/.ssh/authorized_keys`；
  3. **在受信任局域网内按 8.3 节替换为 Alpine 官方 `dropbear`** 以启用密码登录。

### 8.2 不替换 Dropbear 时的多设备连接与应急方案
- **第一台设备（有私钥）还在时**：
  - *方法 A（推荐）*：在备用机生成密钥并查看公钥：
    ```powershell
    if (!(Test-Path "$HOME\.ssh\id_ed25519.pub")) { ssh-keygen -t ed25519 -N "" -f "$HOME\.ssh\id_ed25519" }
    Get-Content "$HOME\.ssh\id_ed25519.pub"
    ```
    将输出的 `ssh-ed25519 AAAA...` 一行追加到 iPad 的 `/home/tablet/.ssh/authorized_keys`，之后备用机即可免密 `ssh tablet@<IPAD_IP>`。
  - *方法 B*：直接把原设备的私钥拷贝到备用机 `~/.ssh/` 目录中（注意保持目录/文件权限仅当前用户可读）。
- **如果第一台设备/私钥彻底丢失且未开启密码登录**：
  - 无法仅凭局域网和密码连入 SSH；
  - 只能通过 USB 数据线进入 **DFU / Orchard 恢复环境**，挂载 Alpine rootfs 分区后手工将新公钥写入 `/home/tablet/.ssh/authorized_keys`（不需要抹除系统数据）。

### 8.3 免重刷开启密码登录（替换 Alpine 官方 Dropbear）
无需重刷机、无需进 DFU，直接把 Orchard 裁剪版替换为 Alpine 官方 `dropbear` 包即可（仅建议在受信任局域网使用）：

```sh
# 1. 先验证源可用，并备份原版 Dropbear
doas /sbin/apk fetch --simulate dropbear
doas mv /usr/sbin/dropbear /usr/sbin/dropbear.orchard.bak

# 2. 安装官方 dropbear（若失败立即执行 mv 还原备份）
doas /sbin/apk add dropbear

# 3. 确认 -s / -g 参数已存在
/usr/sbin/dropbear -h 2>&1 | grep -E '^\s*-[sg]'

# 4. 去掉 /etc/init.d/orchard-ssh 中的 -s，保留 -g（禁止 root 密码登录，允许 tablet 密码+公钥登录）
doas sed -i 's/ -s / /' /etc/init.d/orchard-ssh
grep 'command_args' /etc/init.d/orchard-ssh
# 预期：command_args="-F -E -R -g -W 4194304 -P /run/dropbear.pid"

# 5. 重启 orchard-ssh（不要额外启用 dropbear 服务，避免 22 端口冲突）
doas rc-service orchard-ssh restart
```

验证服务端同时支持公钥与密码认证：

```powershell
ssh -v -o NumberOfPasswordPrompts=0 -o PubkeyAuthentication=no tablet@<IPAD_IP> true 2>&1 | Select-String "Authentications that can continue"
# 预期输出：debug1: Authentications that can continue: publickey,password
```
