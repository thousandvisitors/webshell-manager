# WebShell Manager v2.1 - 网络安全实验工具

> **仅供授权安全测试与教学使用 | For Authorized Security Testing & Education Only**

## 项目简介

模仿"菜刀"(Chopper)软件的 WebShell 管理工具，采用 **反向连接架构**：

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
│   ├── reverse_client.exe         # 反向连接客户端（独立EXE）
│   ├── run_hidden.vbs             # 隐藏窗口启动器（双击即用）
│   ├── shell.php                  # PHP Webshell（备用，需Web服务器）
│   └── server.py                  # Python HTTP模拟服务端（备用测试）
├── client/                        # 监听端（控制设备）
│   ├── main.py                    # 程序入口（源码）
│   ├── webshell_manager.exe       # 监听端（独立EXE）
│   ├── theme.py                   # UI主题（明日方舟风格）
│   ├── config.py                  # 配置管理
│   ├── tcp_server.py              # TCP监听服务（自动接受连接）
│   ├── shell_client.py            # TCP通信核心
│   ├── main_window.py             # 主窗口GUI
│   ├── terminal_tab.py            # 虚拟终端
│   └── file_manager_tab.py        # 文件管理器
├── data/
│   └── config.json                # 监听端配置（端口等）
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

### 配置说明

服务端 `reverse_client.py` 顶部可修改：
```python
LISTENER_HOST = "127.0.0.1"   # 监听端IP（改为控制端IP）
LISTENER_PORT = 4444           # 监听端端口
RECONNECT_INTERVAL = 10        # 重连间隔(秒)
```

监听端可通过菜单 `监听 → 修改监听端口` 动态修改端口。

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
