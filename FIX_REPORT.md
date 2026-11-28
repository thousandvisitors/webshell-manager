# WebShell Manager 反向连接“无法上线”诊断与修复报告

- 仓库：`https://github.com/thousandvisitors/webshell-manager`（本地：`C:\Users\hamdongming\Desktop\projects\webshell-manager`）
- 求助材料：`关于 WebShell Manager v2.1 反向连接无法上线的求助（已排查网络与端口）.pdf`（Theync）
- 结论版本：v2.1 → **v2.2 修复**

---

## 1. 一句话结论

**网络、端口、防火墙都没问题。** 问题出在“服务端程序到底连的是谁”和“失败了没人告诉你”这两件事上：

1. 旧版把 `LISTENER_HOST/PORT` **编译进了 exe**，而 `run_hidden.vbs` 只会启动 `reverse_client.exe`。
   用户在 `reverse_client.py` 里改了公网 IP，双击 VBS 跑的却是旧 exe（默认 `127.0.0.1:4444`），
   于是客户端一直在连自己的本机 4444，云端永远等不到人。
   —— 这和“`nc -lvnp 8080` 能收到数据”完全不矛盾：那次跑的是改过配置的 `.py`。
2. 整条链路**没有任何错误输出**：客户端 `except Exception: pass`，监听端 `except Exception: sock.close()`，
   再叠加 `--windowed` 打包（没有控制台），用户只能看到“程序在跑”和“界面在等”，得不到任何线索。
3. 监听端界面显示的“监听中: 192.168.99.103:8080”是 `gethostbyname(hostname)` 反解出来的地址，
   **不是真实绑定地址**，即使绑错网卡也照样显示“监听中”。

修复后：配置外置、两端都有日志、失败原因人话化、真实绑定地址可见、支持一键自检。

---

## 2. 本地复现与定位过程

| 步骤 | 做法 | 结果 |
|------|------|------|
| 1 | 用原版代码在 Windows 本机起 `TCPListener` + `reverse_client`（127.0.0.1） | **能上线**，`exec/whoami` 正常 → 协议本身没问题 |
| 2 | 模拟界面“重启监听” | 旧连接不断开，客户端永远挂在死连接上，新监听收不到人 |
| 3 | 用 `root.update()` 驱动 GUI（等价“主循环不在分发状态”） | 抓到真实异常：`RuntimeError: main thread is not in main loop`（`root.after` 被后台线程调用），异常被吞、**连接被当场关闭**，界面 0 个 Shell |
| 4 | 用真正 `mainloop()` 驱动 GUI | 正常上线 → 说明 3 是条件触发的隐性 bug，不是必现 |

第 3 步是代码里确实存在的缺陷：TCP 线程直接操作 Tk，只要主循环当时不在分发状态
（刚启动、被模态弹窗/长操作挡住），这一条连接就会被静默丢弃。用户看到的正是“一直等待”。

---

## 3. 根因清单（按对本次故障的贡献排序）

### 3.1 地址写死在 exe 里（最可能直接导致本次现象）

```python
# v2.1 server/reverse_client.py
LISTENER_HOST = "127.0.0.1"   # 改这里
LISTENER_PORT = 4444
```

- PyInstaller `--onefile` 会把这两个常量打进 exe；**打包之后再改 `.py` 不起任何作用**。
- `server/run_hidden.vbs` 硬编码只启动 `reverse_client.exe`，不会退回 `.py`。
- 结果：客户端连 `127.0.0.1:4444` → 本机没人监听 → 每秒/每 10 秒静默重试 → 云端“等待Shell上线”。

### 3.2 全链路静默失败

- 客户端：`except Exception: pass` —— 连接被拒、超时、域名解析失败，全部无感。
- 监听端：`_handle_connection` 里 `except Exception: sock.close()` —— 注册失败/回调失败也不会留下任何痕迹。
- `--windowed` 打包后没有控制台，连 `print` 都没有。

### 3.3 后台线程直接操作 Tk（已复现）

`main_window._on_shell_connected` 在 TCP 线程里调 `self.root.after(...)`，
主循环不在分发状态时抛 `RuntimeError`，被 3.2 的 `except` 吞掉 → 连接关闭。
`run_async` 的回调也同样在后台线程直接改控件，属于同类隐患。

### 3.4 没有 keepalive，静默断链永久卡死

`serve_connection` 阻塞在 `recv`，没有超时也没有 TCP keepalive。
云 NAT 超时、拔网线、监听端进程被墙掉时，客户端会永远卡在一个已经死掉的长连接上，
不重连、不报错。用户会看到“进程在、端口对、就是不上线”。

### 3.5 显示的监听地址是假的

```python
hostname = socket.gethostname()
local_ip = socket.gethostbyname(hostname)   # 192.168.99.103
return f'{local_ip}:{self.port}'
```

这是主机名反解，不是 `bind()` 的地址。即使程序只绑了某块内网网卡，界面照样显示“监听中”。

### 3.6 重启监听不清理旧连接

`TCPListener.stop()` 只关监听套接字，不管已接受的连接；GUI 的 `_restart_listener` 也不清列表。
于是“改端口→重启”后，老客户端还挂在旧连接上永远不回来，列表里还留着死条目。

---

## 4. 修复内容

| 文件 | 改动 | 解决 |
|------|------|------|
| `server/reverse_client.py` | 目标地址改为读 **`config.json`**（优先级：命令行 > 环境变量 `WSM_LISTENER_HOST/PORT` > config.json > 默认值） | 3.1 |
| 同上 | 全量日志 `reverse_client.log`（写在 exe 旁边，2MB 轮转），记录启动配置、每次尝试、失败原因、上线/断线 | 3.2 |
| 同上 | 失败原因人话化：`连接被拒绝` / `连接超时` / `地址解析失败`，各自带处理建议 | 3.2 |
| 同上 | TCP keepalive（Windows 30s/10s），死链约 1 分钟内被发现并重连 | 3.4 |
| 同上 | 前 5 次失败用 1 秒快速重试；新增 `--host/--port/--interval/--check/--keep-console` | 3.2 / 3.4 |
| 同上 | `--check` 发 `probe` 探针做连通性自检（不会在监听端留下假 Shell） | 排查体验 |
| 同上 | `get_system_info` 改用 `shutil.disk_usage`（Windows 上 `os.statvfs` 不存在）；源码运行不再隐藏控制台 | 可观测性 |
| `client/tcp_server.py` | 报告 `getsockname()` 真实绑定地址；绑到非 `0.0.0.0` 时日志告警 | 3.5 |
| 同上 | `data/listener.log` 记录绑定、每个 accept、注册校验、异常堆栈 | 3.2 |
| 同上 | `stop()` 关闭已接受连接并 `join` 接受线程；accept 出错不再杀循环；握手 10s 超时、连接开 keepalive | 3.6 / 稳定性 |
| 同上 | 绑端口前先探测是否已有监听者：Windows 的 `SO_REUSEADDR` 允许两进程同端口，后绑者会静默抢走连接，现在直接报“端口已被占用” | 新增（验收时发现） |
| `tools/verify_reverse_connection.py`（新增） | 一键自检 16 项：上线、exec、probe、重启重连、只改 config 换目标、错误端口日志、端口占用报错 | 可验收 |
| `client/ui_queue.py`（新增） | 线程 → Tk 主线程 的投递队列 + 主线程轮询泵 | 3.3 |
| `client/shell_client.py` | `run_async` 的回调改走 `ui_queue` | 3.3 |
| `client/main_window.py` | 上线回调改 `ui_queue.post`；重启监听时清空列表/标签页；列表项按 `self.shells` 重建；新增 **诊断菜单**（监听自检 / 打开日志目录 / 复制监听信息） | 3.3 / 3.5 / 3.6 |
| `server/run_hidden.vbs` | 优先 exe，缺 exe 时自动退回 `pythonw reverse_client.py`；设置工作目录（改为 UTF-16LE，中文提示不乱码） | 3.1 |
| `client/main.py` / `requirements.txt` | 删掉 v1.0 遗留的 `urllib3` 导入（现在只用标准库）。缺这个包时 `python main.py` 会直接 `ModuleNotFoundError`，界面都起不来 | 启动失败 |
| `server/config.example.json` | 新增配置模板 | 3.1 |
| `README.md` / `build_exe.bat` / `.gitignore` | 配置与日志说明、三步排查表、onefile 被杀的替代方案、忽略运行时文件 | 文档 |

> 兼容性：协议没变（仍是 4 字节大端长度 + JSON），新旧版本可以混跑；
> 新监听端多认一个 `probe` 类型，旧客户端不会发。

---

## 5. 验证结果

环境：Windows 10/11 + Python 3.12，本机回环真实起服务。

| # | 测试 | 结果 |
|---|------|------|
| 1 | 监听端 + 服务端上线，`exec whoami`、`get_cwd` 正常 | PASS |
| 2 | 监听端 `stop()` 后同端口重启，客户端 1 秒内自动回来 | PASS |
| 3 | 监听端日志含 `[listen]/[accept]/[online]` | PASS |
| 4 | 服务端日志含启动配置、`[conn] 已上线` | PASS |
| 5 | 首次运行自动生成 `config.json` | PASS |
| 6 | `--check` 对关闭端口返回 1 并写明“连接被拒绝” | PASS |
| 7 | 环境变量覆盖 config.json | PASS |
| 8 | `probe` 自检拿到 `probe_ack`，不注册 Shell | PASS |
| 9 | **GUI 无 mainloop 场景**（修复前必挂）现在能上线且重启后自动回来、无重复条目 | PASS |
| 10 | GUI 真实 mainloop + 改端口重启 + 新客户端上线 | PASS |
| 11 | `sys.frozen` 模拟：config.json 从 exe 同目录读取 | PASS |
| 12 | **Ubuntu（WSL，Python 3.14）**：绑定、上线、`exec id`、重启重连、日志、keepalive | PASS |
| 13 | 仓库内自检脚本 `tools/verify_reverse_connection.py`：Windows 16/16、Ubuntu 16/16 | PASS |
| 14 | 合计 | **16/16 + 4/4 组 + Linux 全过** |

### 一个现场印证

在标准 Ubuntu 上跑新代码，日志是：

```
[listen] 已绑定 0.0.0.0:18150
describe: 0.0.0.0:18150（监听所有网卡，本机 IP: 127.0.1.1）
```

旧版 `get_listener_address()` 用 `gethostbyname(hostname)`，在 Ubuntu 上通常得到 `127.0.1.1`；
求助者看到的是 `192.168.99.103`（他的 `/etc/hosts` 把主机名指到了那块网卡）。
两个值都和 `bind()` 的实际地址无关——所以“监听中: 192.168.99.103:8080”这句话，
既不能证明绑对了网卡，也不能证明外部连得进来。

### 实锤：用作者自己的旧 exe 复现

本机 `D:\aiproject\webshell-manager` 保留了 v2.1 的构建产物：

| 文件 | 大小 | 构建时间 |
|------|------|----------|
| `client\webshell_manager.exe` | 14.24 MB | 2026-07-17 20:34 |
| `server\reverse_client.exe` | 7.92 MB | 2026-07-17 20:34 |

旧源码 `LISTENER_HOST = "127.0.0.1"`、`LISTENER_PORT = 4444`；
同时它在 `localhost:4444` 和 `0.0.0.0:8080` 各起一个监听后再启动：

```
监听: [4444, 8080]
[HIT] 端口 4444 <- LAPTOP-0N9AEPJ4 (('127.0.0.1', 30178))
端口 4444: 1 个连接
端口 8080: 0 个连接
exe 目录新增文件: 无（说明它不写日志）
VERDICT: CONNECTS_4444
```

结论：**即使 8080 上就有一个可用的监听端，旧 exe 也只连 4444；而且全程不产生任何日志。**
这正是“`nc -lvnp 8080` 能收到数据、换成程序就收不到、界面一直等待”的完整解释。

复现命令（可重跑，已做进程树清理）：

```bash
python tools/lab/probe_old_exe.py --exe "D:\aiproject\webshell-manager\server\reverse_client.exe" --ports 4444,8080
```

### 已知限制

本机（Defender 实时防护开启）会**静默杀掉 PyInstaller `--onefile` 产物**——
用同参数的“hello world”验证同样退出码 `-1`，而 `--onedir` 正常。
因此打包后的真实 exe 未能在本机跑通，frozen 路径改用 `sys.frozen/sys.executable` 逻辑模拟验证。
这一点本身也是现场的一种可能：**如果服务端目录里连 `reverse_client.log` 都没有，说明进程根本没起来**。

---

## 6. 给用户的三步排查（也写进 README 了）

1. **服务端在连谁** → `server/reverse_client.log` 第一屏的 `[boot] 目标地址`。
2. **监听端绑在哪** → `data/listener.log` 的 `[listen] 已绑定` + 界面左下角真实地址。
3. **本机监听是否可用** → 菜单 `诊断 → 监听自检`。

三种典型日志与处置：

| 日志 | 处置 |
|------|------|
| `连接被拒绝` | 监听端没开 / 端口不一致 / 绑错网卡 |
| `连接超时` | 公网 IP 错、安全组没放行、服务器防火墙丢 SYN |
| `地址解析失败` | `listener_host` 还是占位符或写错 |
| 没有日志文件 | 进程没起来（杀软 / onefile 解包失败），换 `--onedir` 或跑源码 |

---

## 7. 追加修复：文件管理四个操作参数错位（2026-11-28）

真机双机联调时，VM 上线后点“上传”弹出：

```
FileManagerTab._do_upload() takes 3 positional arguments but 4 were given
```

原因是 `run_async(func, callback, *args)` 最终执行 `func(*args)`，而调用点多传了一个参数。
逐个核对后发现**不止上传**，上传 / 下载 / 编辑读取 / 删除 四处都错位：

| 位置 | 调用点 | 目标签名 | 结果 |
|------|--------|----------|------|
| `_upload` | 传 3 个（`local, remote, filename`） | `_do_upload(local, remote)` = 2 | TypeError |
| `_download` | 传 3 个（`remote, save, name`） | `_do_download(remote, save)` = 2 | TypeError |
| `_edit_file` | 传 3 个（`path, name, path`） | `client.read_file(path)` = 1 | TypeError |
| `_delete` | 传 2 个（`path, name`） | `client.delete_path(path)` = 1 | TypeError |

修复：

- 上传/下载：去掉多余实参；
- 编辑：新增 `_do_read()` 返回 `(content, name, path)`，与 `_on_read_done` 的解包顺序对齐；
- 删除：回调改用 `lambda ok, res: self._on_delete_done(ok, res, name)` 补 `name`；
- 顺手加固：`_do_upload` / `_do_save` 检查返回的 `status`，服务端失败时抛异常，
  不再“显示上传成功但文件没写进去”。

新增两个工具：

```bash
python tools/lab/check_async_calls.py   # 静态核对所有 run_async 调用点参数个数
python tools/lab/test_file_ops.py       # 真实链路跑 上传/下载/读/存/删/改名/建目录
```

验证结果：

| 项 | 结果 |
|----|------|
| 静态检查（10 个调用点） | 全部匹配；把 bug 改回去能被抓出（负向对照通过） |
| 文件操作真实链路 | **14/14 通过**（含 4KB 二进制 + 中文内容一致性、非法路径必须报错） |
| 反向连接自检 | 16/16 通过（无回归） |
| 真机复测 | VM `test1-win11` 上线；监听端重启后 **6 秒自动回连** |

---

## 8. 安全加固（v2.3）：双向认证 + 会话加密

对应 `SECURITY_REVIEW.md` 的 F1/F2/F3。

**协议**（`client/wsm_protocol.py` 与 `server/wsm_protocol.py`，两份必须字节一致，自检会校验）：

```
客户端 → {type:auth, proto:3, nonce, ts, mac=HMAC(psk,"register|nonce|ts")}
监听端 → 校验 mac/时间戳/nonce 重放 → {type:auth_ok, proof=HMAC(psk,"ok|nonce")}
客户端 → 校验 proof（防冒充监听端）
双方   → 会话密钥 = HMAC(psk,"session|nonce")，此后所有帧 AES-GCM 加密
```

**行为**：

| 场景 | 结果 |
|------|------|
| 两端 `auth_key` 一致 | 双向认证通过，通道加密，日志 `[auth] 认证通过` |
| 客户端密钥错 | 监听端 `[auth-fail] reason=bad_mac`，断开 |
| 监听端是冒充的（没密钥） | 客户端校验 proof 失败，**不发送任何主机信息** |
| 重放同一 nonce | `reason=replay`，断开 |
| 时间戳偏差 > 5 分钟 | `reason=stale`，断开 |
| 旧客户端（无 auth 包）连加密监听端 | `reason=no_auth`，断开 |
| 配置了 key 但缺 `cryptography` | **拒绝启动**，不静默降级 |
| 未配置 key | 兼容明文模式，日志 `[warn]` + `enc=plain` |

**回归**：`tools/lab/test_auth.py` **12/12 通过**（正确密钥上线+加密、错误密钥、明文客户端、
重放、过期、篡改、proof 伪造）。全量 `tools/lab/run_all_checks.py` 一次跑完：
协议一致性 + 16 + 14 + 12 + 静态检查。

**顺带的工程改动**：

- 重连改为指数退避 + 30% 抖动（原来固定 1s/10s，断网时会打周期性风暴），上限 300s
- 单条命令输出上限 2MB，超出截断并标注原始大小（防 `type 大文件` 打爆内存/链路）
- 监听端界面与日志显式标注 `enc=plain` / 认证指纹，未启用认证时状态栏常驻告警

---

## 9. 下一步建议（可选）

- `build_exe.bat` 增加一个 `--onedir` 分支，遇到杀软误杀时一键切换。
- 监听端把 `listener_host` 做成下拉框（默认 `0.0.0.0`），避免手改 `data/config.json`。
- 客户端注册包已带 `client_ver/client_mode/target`，界面可显示“对方是 exe 还是源码、连的哪个地址”，
  现场排查会更快。
