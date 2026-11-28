# 双机实测手册：本机（监听端）+ Windows 11 虚拟机（服务端）

> 用一台物理机 + 一台 Win11 VM 复刻 Theync 的“两机反向连接”，不需要公网服务器。
> 目标：证明**旧版必挂的那一步**（改地址后仍连旧地址）现在能过，并且失败时一定有话说。

---

## 1. 拓扑与地址（先定死，别中途改）

```
┌──────────────────────────── 主机（Windows）────────────────────────────┐
│  监听端：python client\main.py  →  0.0.0.0:8080                        │
│  虚拟机看到的地址：192.168.111.1  (VMware VMnet8 / NAT)                 │
└────────────────────────────────────────────────────────────────────────┘
                                   ▲
                                   │ 反向连接：VM → 192.168.111.1:8080
                                   │
┌──────────────────────── Windows 11 虚拟机 ────────────────────────────┐
│  服务端：python server\reverse_client.py                               │
│  config.json: { "listener_host": "192.168.111.1", "listener_port": 8080 }│
│  VM 自身 IP：192.168.111.x（NAT 分配）                                  │
└────────────────────────────────────────────────────────────────────────┘
```

**为什么用 NAT（VMnet8）而不是桥接**：地址固定为 `192.168.111.1`，不依赖 WiFi 是否允许桥接，
也不会因为换了 WiFi 就变。桥接（VMnet0）作为备选，主机地址是 `10.32.129.60`。

| 模式 | VM 该填的 host | 适用 |
|------|----------------|------|
| NAT（VMnet8）✅ 推荐 | `192.168.111.1` | 默认，最稳 |
| 桥接（VMnet0） | `10.32.129.60`（取主机 WLAN 地址） | WiFi 允许桥接时 |
| 仅主机（VMnet1） | `192.168.13.1` | 完全离线实验 |

> 地址会变：跑 `tools\lab\check_host.ps1` 会直接打印“虚拟机该填哪个”。

---

## 2. 备料（10 分钟）

### 2.1 主机

```powershell
# 1) 看地址、端口、防火墙现状（只读，不用管理员）
powershell -ExecutionPolicy Bypass -File tools\lab\check_host.ps1 -Port 8080
```

管理员 PowerShell 里放行端口（只需一次）：

```powershell
New-NetFirewallRule -DisplayName "WSM Lab TCP 8080" -Direction Inbound `
  -Protocol TCP -LocalPort 8080 -Action Allow -Profile Any
```

> `-Profile Any` 是关键：VMware 的 VMnet 网卡常被识别为“未识别网络”（Public），
> 只给 Private 放行会莫名其妙连不上。

### 2.2 虚拟机

1. 网络适配器设为 **NAT**（VMware：虚拟机设置 → 网络适配器 → NAT）
2. 装 Python 3.10+（勾选 Add python.exe to PATH），`python --version` 能出版本
3. 把整个 `webshell-manager` 文件夹拷进 VM（拖拽 / 共享文件夹 / git clone 都行）
4. 关掉 VM 里的代理/VPN（会劫持去 `192.168.111.1` 的路由）

### 2.3 两边都能看到的“基线”

```powershell
# VM 里
ping 192.168.111.1
Test-NetConnection 192.168.111.1 -Port 8080     # 此刻应为 False（还没监听）
```

---

## 3. 步骤 A：主机起监听端

```powershell
cd webshell-manager\client
python main.py
```

1. 菜单 `监听 → 修改监听端口` → `8080` → **应用并重启**
2. 检查左下角：必须是 `监听中: 0.0.0.0:8080`
3. 菜单 `诊断 → 监听自检` → 弹“监听正常”
4. 命令行复核：

```powershell
Get-NetTCPConnection -LocalPort 8080 -State Listen |
  Select-Object LocalAddress, LocalPort, OwningProcess
# 期望 LocalAddress = 0.0.0.0
```

**此时再去 VM 里测连通性，必须变成 True**：

```powershell
Test-NetConnection 192.168.111.1 -Port 8080
# TcpTestSucceeded : True
```

> 这一步就把“网络/防火墙”和“程序”彻底分开了。如果这里还是 False，
> 先别动代码，按第 7 节排查。

---

## 4. 步骤 B：VM 里配置并自检

```powershell
cd webshell-manager
powershell -ExecutionPolicy Bypass -File tools\lab\setup_client.ps1 -HostIP 192.168.111.1 -Port 8080
```

脚本会做三件事：测 TCP、写 `server\config.json`、跑一次 `--check`。

期望输出结尾：

```
[check] 目标 192.168.111.1:8080  timeout=15s
[check] TCP 连接成功，耗时 0.00xs，本端 ('192.168.111.x', xxxxx)
[check] 监听端应答正常（probe_ack），链路完全可用
--check 退出码: 0  (0=链路可用)
```

同时主机监听端会多一行（不是 Shell，是探针）：

```
[probe] 自检连接成功 192.168.111.x:xxxxx
```

> 探针不会在列表里留下假 Shell，可以放心多点几次。

---

## 5. 步骤 C：正式上线（主用例）

```powershell
cd server
python reverse_client.py          # 调试：有控制台，日志直接刷屏
# 后台静默：pythonw reverse_client.py
```

### 通过判据（5 项全中）

| 位置 | 期望 |
|------|------|
| VM 控制台/日志 | `[boot] 目标地址: 192.168.111.1:8080` → `[conn] 已上线` |
| 主机界面 | 左侧出现 VM 的主机名 + `192.168.111.x:xxxxx` |
| 主机 `data/listener.log` | `[online] <VM主机名> (192.168.111.x:xxxxx) client=v2.2 target=192.168.111.1:8080` |
| 虚拟终端 | `whoami`、`ipconfig` 有输出；`cd C:\` 后 `cd` 显示 C:\ |
| 文件管理 | 能看到 `C:` `D:`，能进目录、能读文件 |

### 用例矩阵（照表打勾）

| # | 操作 | 期望 |
|---|------|------|
| 1 | 首次上线 | 列表 1 条，终端可用 |
| 2 | 终端 `cd C:\Windows` → `cd` | 回显 `C:\Windows`（cd 持久化） |
| 3 | 文件管理进 `C:\`，下载一个小文件 | 能下载到主机 |
| 4 | 主机菜单 `监听 → 重启监听` | **5 秒内**列表重新出现 |
| 5 | 主机任务管理器结束 `python.exe` → 重新 `python main.py` | 5 秒内回来 |
| 6 | VM 里禁用网络适配器 30 秒再启用 | 约 30–60 秒内自动重连（keepalive + 1s 快重试） |
| 7 | VM 里再开一个 `python reverse_client.py` | 列表变 2 条（多 Shell） |
| 8 | 主机再开一个 `python main.py` | 提示“端口 8080 已被占用” |

### 负向用例（证明不再静默）

| # | 故意做错 | 必须看到 |
|---|----------|----------|
| 9 | `config.json` 端口改 `8081` | 日志 `连接被拒绝：192.168.111.1:8081 上没有程序在监听`，每 10 秒一条 |
| 10 | `listener_host` 改 `CHANGE_ME` | 日志 `地址解析失败：无法解析 'CHANGE_ME'` |
| 11 | 改回正确值，不重启任何服务 | 下一轮自动 `[conn] 已上线` |
| 12 | 主机把监听端口改成 8088，VM 不改 | VM 日志 `连接被拒绝`；主机界面仍是 `0.0.0.0:8088` |

---

## 6. 步骤 D：对照实验（证明修的是根因）

这是最重要的一步，**只改配置、不重新打包**：

1. 在 VM 里打包一次（先不要改任何配置）：

```powershell
cd webshell-manager
build_exe.bat          # 或只打服务端：
python -m PyInstaller --onedir --windowed --name reverse_client --distpath server server\reverse_client.py
```

2. 确认 `server\config.json` 指向 `192.168.111.1:8080`，运行 `server\reverse_client.exe`
   → 应上线。

3. **不动 exe**，把 `config.json` 端口改成 `8081`，重启 exe
   → 日志立刻变成“连接被拒绝：...:8081”，说明 exe 读的是外部配置。

4. 改回 8080，再次运行 → 重新上线。

> 旧版在这一步会**完全无反应**：地址被编译进 exe，改配置无效，而且没有任何日志。
> 这就是 Theync 遇到的现象。

### 真·旧版 A/B（你手上就有旧 exe，不用 clone）

本机 `D:\aiproject\webshell-manager` 保留了 v2.1 的两个产物：

| 文件 | 用途 |
|------|------|
| `server\reverse_client.exe` | 旧版木马端（写死 `127.0.0.1:4444`，无日志） |
| `client\webshell_manager.exe` | 旧版监听端（显示的监听地址是假的，无日志） |

**A（旧版，应当失败）**

1. 把 `D:\aiproject\webshell-manager\server\reverse_client.exe` 拷进 VM 任意目录
2. 主机监听端保持 8080 不变
3. VM 里双击/运行这个 exe
4. 预期：主机界面**永远等待**；VM 目录里**不产生任何日志**；
   VM 的 `netstat -ano | findstr 4444` 能看到它在连 `127.0.0.1:4444`

> 想更直观：在 VM 里把 `D:\aiproject` 整个拷过去，用旧监听端 `webshell_manager.exe` 改端口到 8080，
> 再跑旧 exe——界面会一直“等待Shell上线…”，因为旧客户端只认 4444。

**B（新版，应当通过）**

1. 用新代码 + `config.json` 指向 `192.168.111.1:8080`
2. 运行 `python reverse_client.py` 或新打的 exe
3. 预期：5 项判据全中，日志第一行就是 `[boot] 目标地址: 192.168.111.1:8080`

**一次性取证（在主机上跑，不需要 VM）**

```powershell
python tools\lab\probe_old_exe.py --exe "D:\aiproject\webshell-manager\server\reverse_client.exe" --ports 4444,8080
```

实测输出（已在本机验证）：

```
端口 4444: 1 个连接
端口 8080: 0 个连接
exe 目录新增文件: 无（说明它不写日志）
VERDICT: CONNECTS_4444
```

即：**8080 上明明有监听，旧 exe 也只连 4444，且不留任何痕迹**——这就是对方遇到的现象。

---

## 7. 连不上时的排查顺序（VM 环境专用）

| 现象 | 最可能原因 | 处理 |
|------|-----------|------|
| VM 里 `Test-NetConnection` 一直 False | 主机防火墙没放行 / 监听没绑 0.0.0.0 | 加 `-Profile Any` 规则；看界面地址 |
| ping 通但端口不通 | 防火墙（ICMP 和 TCP 是两套规则） | 只测端口，别用 ping 判断 |
| 时通时不通 | 主机连了 VPN / 多个网卡抢路由 | 断开 VPN；`Get-NetRoute` 看默认路由 |
| config 填 `10.32.x.x` 连不上 | VM 是 NAT 模式，看不到 WiFi 网段 | 改填 `192.168.111.1` |
| 桥接模式连不上 | WiFi 网卡不允许桥接 | 换 NAT |
| VM 里 `python` 报“应用商店” | 装的是 Store 占位符 | 装 python.org 版本并勾 PATH |
| exe 双击没反应、无日志 | Defender 杀 `--onefile` | 用 `--onedir` 或直接跑 `.py` |
| 主机端口被占 | 上次的实例没退 | `Get-NetTCPConnection -LocalPort 8080 -State Listen` 找 PID 结束 |

---

## 8. 证据包（发人/留档）

```powershell
# VM 侧
netstat -ano | findstr 8080
type server\reverse_client.log        # 前 20 行含 [boot] 目标地址
```

```powershell
# 主机侧
Get-NetTCPConnection -LocalPort 8080 | Select-Object LocalAddress,LocalPort,RemoteAddress,State
Get-Content data\listener.log -Tail 30 -Encoding UTF8
```

外加：主机界面截图（左下角地址 + Shell 列表 + 终端 `whoami`）。

---

## 9. 时间预算

| 阶段 | 时间 |
|------|------|
| 备料（VM 网络 + Python + 拷代码） | 10 min |
| 步骤 A/B（监听端 + 自检） | 5 min |
| 步骤 C（12 条用例） | 15 min |
| 步骤 D（打包对照） | 10 min |
| 合计 | ~40 min |

**只想快速验证**：做 步骤 A → B → C 的 #1/#4/#9 三条，10 分钟即可判定。
