# WebShell Manager v2.2 - 网络安全实验工具

> **仅供授权安全测试与教学使用 | For Authorized Security Testing & Education Only**

## 项目简介

 WebShell 管理工具，采用 **反向连接架构**：

- **服务端**（部署在目标设备）：静默运行（无CMD窗口），每10秒主动连接监听端
- **监听端**（运行在控制设备）：开启TCP监听，自动接受服务端连接，下发命令管理目标

### v1.0 → v2.0 → v2.1 架构变化

| 特性 | v1.0 (HTTP正向) | v2.0 (TCP反向) | v2.1 (全盘访问+EXE) |
|------|-----------------|----------------|---------------------|
| 连接方向 | 控制端 → 目标 | 目标 → 控制端 | 目标 → 控制端 |
| 协议 | HTTP POST | TCP长连接 | TCP长连接 |
| 服务端窗口 | 需要Web服务器 | 无窗口(静默运行) | 无窗口(静默运行) |
| 连接方式 | 手动添加Shell | 自动接受连接 | 自动接受连接 |
| 重连机制 | 无 | 每10秒自动重连 | 连接断开后自动重连 |
| 文件访问 | 单盘 | 单盘 | **全盘(所有盘符)** |
| 终端cd | 不持久 | 不持久 | **cd持久化(跨命令)** |
| 打包 | 需Python环境 | 需Python环境 | **独立EXE，免环境** |

### v2.2 修复：反向连接“上线不了”

| 问题 | 旧行为 | 现在 |
|------|--------|------|
| 地址写死 | 改 `reverse_client.py` 但跑的是旧 exe，静默连 127.0.0.1 | 读外部 `config.json`，改完不用重新打包 |
| 失败无感知 | `except Exception: pass`，什么都不提示 | 日志写明“拒绝/超时/解析失败”，并给处理建议 |
| 静默断链 | 网络静默断开后永久卡在死连接上 | TCP keepalive，约 1 分钟内发现并重连 |
| 绑定地址误导 | 显示主机名反解出来的 IP，看不出绑了哪块网卡 | 显示 `getsockname()` 真实绑定地址 |
| 跨线程操作 Tk | 后台线程调 `root.after`，可能抛 `main thread is not in main loop` 并丢弃连接 | 统一走 `ui_queue`，后台线程只投递 |
| 重启监听残留 | 旧连接不断、旧列表不清 | 重启时关闭旧连接、清空列表与标签页 |

## 功能特性

| 功能模块 | 说明 |
|---------|------|
| 自动监听 | 启动即监听，自动接受反向连接 |
| Shell管理 | 实时显示上线Shell，支持多连接 |
| 虚拟终端 | 远程执行系统命令，支持cd持久化、命令历史(↑↓) |
| 文件管理 | 全盘浏览(我的电脑→各盘符)，上传/下载/编辑/删除/重命名 |
| 静默运行 | 服务端无CMD窗口，EXE直接运行或VBS启动 |
| 自动重连 | 连接断开后每10秒自动重连 |
| 独立EXE | 无需Python环境，双击即可运行 |

## 项目结构

```
webshell-manager/
├── server/                        # 服务端（部署在目标设备）
│   ├── reverse_client.py          # 反向连接客户端（源码）
│   ├── reverse_client.exe         # 反向连接客户端（独立EXE，由 build_exe.bat 生成）
│   ├── config.json                # 连接目标配置（自动生成，改完不用重新打包）
│   ├── config.example.json        # 配置模板
│   ├── reverse_client.log         # 运行日志（排查连不上时看这个）
│   ├── run_hidden.vbs             # 隐藏窗口启动器（双击即用）
│   ├── shell.php                  # PHP Webshell（备用，需Web服务器）
│   └── server.py                  # Python HTTP模拟服务端（备用测试）
├── client/                        # 监听端（控制设备）
│   ├── main.py                    # 程序入口（源码）
│   ├── webshell_manager.exe       # 监听端（独立EXE）
│   ├── theme.py                   # UI主题（明日方舟风格）
│   ├── config.py                  # 配置管理
│   ├── tcp_server.py              # TCP监听服务（自动接受连接 + 日志）
│   ├── ui_queue.py                # 后台线程 → Tk 主线程 的安全投递
│   ├── shell_client.py            # TCP通信核心
│   ├── main_window.py             # 主窗口GUI
│   ├── terminal_tab.py            # 虚拟终端
│   └── file_manager_tab.py        # 文件管理器
├── data/
│   ├── config.json                # 监听端配置（端口等）
│   └── listener.log               # 监听端日志
├── tools/
│   └── verify_reverse_connection.py  # 一键反向连接自检
├── build_exe.bat                  # 一键打包EXE脚本
├── requirements.txt
└── README.md
```

## 快速开始

### 方式一：直接使用 EXE（推荐，免环境）

**启动监听端：**
```
双击 client/webshell_manager.exe
```

**启动服务端：**
```
双击 server/run_hidden.vbs        （隐藏窗口运行，推荐）
或双击 server/reverse_client.exe    （直接运行）
```

### 方式二：Python 源码运行

**启动监听端：**
```bash
cd D:\aiproject\webshell-manager\client
python main.py
```

**启动服务端：**
```bash
cd D:\aiproject\webshell-manager\server
pythonw reverse_client.py          # 无窗口运行
# 或 python reverse_client.py      # 调试模式
```

### 连接流程

1. 启动监听端 → 自动在 `0.0.0.0:4444` 开启TCP监听
2. 启动服务端 → 立即连接监听端
3. 监听端GUI左侧自动显示上线Shell
4. 双击Shell条目 → 激活终端和文件管理

### 配置说明（v2.2 起不需要重新打包）

服务端的连接目标写在 **`server/config.json`**，不是写死在代码里。首次运行会自动生成：

```json
{
  "listener_host": "你的服务器公网IP",
  "listener_port": 4444,
  "reconnect_interval": 10,
  "auth_key": ""
}
```

优先级：`命令行参数` > `环境变量(WSM_LISTENER_HOST / WSM_LISTENER_PORT / WSM_AUTH_KEY)` > `config.json` > 源码默认值。

```bash
# 临时指定目标，不碰配置文件
python reverse_client.py --host 1.2.3.4 --port 4444

# 只做一次连通性自检（把结论写进 reverse_client.log）
python reverse_client.py --check
```

监听端可通过菜单 `监听 → 修改监听端口` 动态修改端口，也可菜单 `诊断 → 监听自检 / 打开日志目录` 排查。

### 认证与加密（v2.3）

**没有 `auth_key` 时，任何能连上端口的人都能接入，任何能在 config 指定地址监听的人都能控制这台机器。**
`auth_key` 就是用来堵这两个洞的。

启用方式（两端写同一个值，32 位十六进制）：

```json
"auth_key": "9f2c....（32 个 hex 字符）"
```

- 监听端：菜单 `诊断 → 认证密钥…` 自动生成并写入 `data/config.json`，弹窗给出密钥
- 服务端：把同一个值写进 `server/config.json`，重启

启用后：

| 能力 | 说明 |
|------|------|
| 双向认证 | 客户端校验监听端发回的 `proof`，失败即断开（防冒充监听端） |
| 抗重放 | nonce 一次性，重复使用被拒；时间戳偏差 > 5 分钟被拒 |
| 会话加密 | 认证通过后用 AES-GCM 加密全部帧，帧内自带完整性校验（需 `cryptography`） |
| 审计 | 监听端日志记录 `[auth]` / `[auth-fail] reason=...` |

缺少 `cryptography` 时，配置了 `auth_key` 会**直接拒绝启动**，不会静默降级成明文。
只在隔离实验环境里图省事，才留空 `auth_key`（监听端会持续告警，日志里 `enc=plain`）。

### 日志在哪

| 端 | 文件 | 内容 |
|----|------|------|
| 服务端 | `reverse_client.log`（exe/脚本旁） | 每次连接尝试、失败原因（拒绝/超时/解析失败）、上线与断线 |
| 监听端 | `data/listener.log` | 监听绑定地址、每个 TCP 连接、注册校验结果、异常堆栈 |

**连不上时先看服务端日志**：它会明确写出是“连接被拒绝（监听端没开/端口不对）”“连接超时（IP 或安全组）”
还是“地址解析失败（host 没改）”，不会再静默重试。

### 一键自检（本机，不需要公网服务器）

```bash
python tools/verify_reverse_connection.py
```

会在 127.0.0.1 上真实起监听端 + 服务端进程，覆盖上线、命令、探针、重启重连、
只改 config.json 换目标、错误端口日志等 16 项，最后打印 `16/16 通过`。

- 双机（公网服务器 + Windows）：按 `TEST_PLAN.md`
- 本机 + Windows 11 虚拟机（VMware NAT）：按 `LAB_TEST_PLAN.md`，配套 `tools\lab\` 下的脚本

### 文件管理回归

```bash
python tools/lab/test_file_ops.py       # 上传/下载/读/存/删/改名/建目录，真实链路 14 项
python tools/lab/check_async_calls.py   # 静态核对 run_async 参数个数（防“多传一个参数”类崩溃）
```

### 一键全量检查

```bash
python tools/lab/run_all_checks.py
```

依次跑：协议文件一致性 → 反向连接 16 项 → 文件操作 14 项 → 认证/加密 12 项 → 静态参数检查。
任何一项失败，退出码非 0，可以直接挂到 CI 上。

## 重新打包 EXE

```bash
# 安装 PyInstaller（仅需一次）
pip install pyinstaller

# 一键打包
双击 build_exe.bat
```

## 通信协议

基于TCP长连接，JSON消息 + 4字节大端长度头：

```
[4字节长度][JSON数据]
```

### 支持的命令

| action | 功能 | 参数 |
|--------|------|------|
| `exec` | 执行系统命令（cd持久化） | `cmd`(base64) |
| `ls` | 列出目录（支持DRIVES盘符视图） | `path`(base64) |
| `get_cwd` | 获取当前工作目录 | - |
| `list_drives` | 列出所有盘符 | - |
| `download` | 下载文件 | `path`(base64) |
| `upload` | 上传文件 | `path` + `content`(base64) |
| `read` | 读取文件 | `path`(base64) |
| `save` | 保存文件 | `path` + `content`(base64) |
| `delete` | 删除文件/目录 | `path`(base64) |
| `rename` | 重命名/移动 | `old` + `new`(base64) |
| `mkdir` | 创建目录 | `path`(base64) |
| `chmod` | 修改权限 | `path` + `mode` |

## 排查：服务端连不上 / 监听端一直“等待Shell上线”

按顺序做，基本三步能定位：

**1. 服务端到底在连谁？**
看 `server/reverse_client.log` 第一屏：

```
[boot] 目标地址: 1.2.3.4:8080  重连间隔: 10s
```

如果不是公网 IP，就是配置没生效（旧版把地址编译进 exe，改 `.py` 不生效；v2.2 改成读 `config.json`）。
日志里还会直接写失败原因：

| 日志 | 含义 | 处理 |
|------|------|------|
| `连接被拒绝` | 端口没人监听 | 监听端没启动 / 端口不一致 / 绑错网卡 |
| `连接超时` | SYN 没回来 | 公网 IP 写错、安全组没放行、服务器防火墙丢包 |
| `地址解析失败` | host 不是有效 IP/域名 | 改 `config.json` 的 `listener_host` |

**2. 监听端到底绑在哪？**
看 `data/listener.log` 的 `[listen] 已绑定 0.0.0.0:8080`。
界面左下角现在显示的是真实绑定地址；如果显示的不是 `0.0.0.0`，说明 `data/config.json` 里的
`listener_host` 被改成了某块网卡，改成 `0.0.0.0` 再重启监听。

**3. 本机监听是否真的能用？**
菜单 `诊断 → 监听自检`：它会连一次 `127.0.0.1:端口` 并等应答。

- 自检通过 → 监听端没问题，问题在服务端配置或中间的防火墙/NAT。
- 自检失败 → 端口被占用或监听线程没起来，看 `data/listener.log`。

> 云服务器上如果 `nc -lvnp 8080` 能收到数据、换成程序就收不到，通常是**监听地址绑错网卡**
> 或**客户端连的不是同一个端口**，而不是防火墙问题。

**0. 先看有没有日志文件**

- `server/reverse_client.log` 不存在 → 服务端进程**根本没启动成功**。
  常见于 Windows 11 Defender / 第三方杀软直接把 PyInstaller `--onefile` 包干掉（双击毫无反应），
  或跑的不是你以为的那个 exe。先换 `--onedir` 打包，或 `python reverse_client.py` 跑源码验证。
- 日志存在但一直在报错 → 按上表对号入座。

## 安全提示

⚠️ **本工具仅供以下合法用途使用：**
- 网络安全课程实验教学
- 已授权的渗透测试
- 安全研究与攻防演练

⚠️ **严禁用于未经授权的系统入侵或任何违法违规活动**

## 技术要点

1. **反向连接**：服务端主动连接控制端，绕过目标防火墙的入站限制
2. **静默执行**：`CREATE_NO_WINDOW` 标志 + `hide_console()`，命令执行不弹窗
3. **自动重连**：连接断开后定时重连，保证持续控制
4. **TCP长连接**：一次连接持续使用，减少网络特征
5. **JSON协议**：结构化通信，4字节长度前缀解决TCP粘包
6. **多线程**：每个连接独立线程，GUI不阻塞
7. **cd持久化**：全局 `current_cwd` 变量，跨命令保持工作目录
8. **全盘访问**：`DRIVES` 虚拟路径，支持所有盘符浏览

## 防御对策（学习目的）

1. **出站流量监控**：检测异常的外连请求
2. **进程监控**：监控 `reverse_client.exe` / `pythonw.exe` 等无窗口进程
3. **网络隔离**：限制服务器出站访问
4. **EDR/XDR**：检测反向连接行为模式
5. **文件完整性监控**：检测植入的脚本文件
6. **应用白名单**：限制可执行程序
