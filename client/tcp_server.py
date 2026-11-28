# -*- coding: utf-8 -*-
"""
TCP监听服务 - 在控制端运行
自动接受服务端的反向连接，为每个连接创建ShellClient实例
通过回调通知GUI有新Shell上线

v2.2 改动：
  1. 对外报告“真实绑定地址”(getsockname)，不再用主机名反解，避免显示 0.0.0.0 之外的假地址。
  2. 接受/拒绝/异常全部写日志 data/listener.log，排查时能看到 SYN 到底有没有到。
  3. stop() 会关掉已接受的连接并等接受线程退出，避免重启监听后端口处于“半死”状态。
  4. 每个连接开启 TCP keepalive，并给注册握手加超时，防止僵尸连接占线程。
"""

import errno
import json
import os
import socket
import struct
import sys
import threading
import time
import traceback

import wsm_protocol as proto

LOG_MAX_BYTES = 2 * 1024 * 1024
_log_lock = threading.Lock()
_log_path = None


def set_log_path(path):
    """由界面层指定日志位置（一般是 data/listener.log）"""
    global _log_path
    _log_path = path


def get_log_path():
    return _log_path


def log(msg):
    line = '%s %s' % (time.strftime('%Y-%m-%d %H:%M:%S'), msg)
    with _log_lock:
        try:
            print(line, flush=True)
        except Exception:
            pass
        path = _log_path
        if not path:
            return
        try:
            folder = os.path.dirname(path)
            if folder and not os.path.isdir(folder):
                os.makedirs(folder, exist_ok=True)
            if os.path.exists(path) and os.path.getsize(path) > LOG_MAX_BYTES:
                try:
                    os.replace(path, path + '.1')
                except Exception:
                    pass
            with open(path, 'a', encoding='utf-8') as f:
                f.write(line + '\n')
        except Exception:
            pass


def enable_keepalive(sock, idle=30, interval=10):
    """开启 TCP 保活，及时发现静默断开的连接"""
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
    except Exception:
        return
    if hasattr(socket, 'SIO_KEEPALIVE_VALS'):
        try:
            sock.ioctl(socket.SIO_KEEPALIVE_VALS, (1, idle * 1000, interval * 1000))
            return
        except Exception:
            pass
    for opt, val in (('TCP_KEEPIDLE', idle), ('TCP_KEEPINTVL', interval), ('TCP_KEEPCNT', 3)):
        if hasattr(socket, opt):
            try:
                sock.setsockopt(socket.IPPROTO_TCP, getattr(socket, opt), val)
            except Exception:
                pass


def send_msg(sock, msg):
    """发送JSON消息(带4字节长度头)"""
    data = json.dumps(msg).encode('utf-8')
    sock.sendall(struct.pack('>I', len(data)) + data)


def recvall(sock, n):
    """接收指定字节数"""
    data = b''
    while len(data) < n:
        try:
            packet = sock.recv(n - len(data))
        except (ConnectionResetError, OSError):
            return None
        if not packet:
            return None
        data += packet
    return data


def recv_msg(sock):
    """接收JSON消息"""
    raw_len = recvall(sock, 4)
    if not raw_len:
        return None
    msg_len = struct.unpack('>I', raw_len)[0]
    if msg_len <= 0 or msg_len > 64 * 1024 * 1024:
        return None
    data = recvall(sock, msg_len)
    if data is None:
        return None
    try:
        return json.loads(data.decode('utf-8', errors='replace'))
    except Exception:
        return None


def local_bind_addresses():
    """本机所有 IPv4 地址，用于在界面上提示“客户端该连哪里”"""
    addrs = set()
    try:
        hostname = socket.gethostname()
        for info in socket.getaddrinfo(hostname, None, socket.AF_INET):
            addrs.add(info[4][0])
    except Exception:
        pass
    addrs.discard('0.0.0.0')
    addrs.discard('127.0.0.1')
    return sorted(addrs)


class TCPListener:
    """TCP监听器 - 自动接受反向连接"""

    def __init__(self, port=4444, host='0.0.0.0', on_shell_connected=None, auth_key=''):
        self.port = port
        self.host = host
        self.on_shell_connected = on_shell_connected
        self.auth_key = (auth_key or '').strip()
        self.running = False
        self.server_socket = None
        self.connected_shells = []  # 已连接的ShellClient列表
        self.bind_ip = None
        self.bind_port = None
        self._thread = None
        self._replay = set()
        self._replay_lock = threading.Lock()

    def _port_already_listening(self):
        """探测端口上是否已经有监听者。

        Windows 的 SO_REUSEADDR 语义和 Linux 不同：它允许两个进程绑同一个端口，
        后绑的会悄悄抢走连接，表现就是“界面显示监听中，但连接跑到旧实例去了”。
        所以绑之前先连一下 127.0.0.1:port，有人应答就明确报错。
        """
        if self.host not in ('0.0.0.0', ''):
            return False
        try:
            probe = socket.create_connection(('127.0.0.1', self.port), timeout=0.5)
            probe.close()
            return True
        except OSError:
            return False

    def start(self):
        """启动监听"""
        if self._port_already_listening():
            raise OSError(errno.EADDRINUSE,
                          '端口 %d 已被占用（可能已经有一个监听端在运行）' % self.port)

        self.running = True
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind((self.host, self.port))
        except OSError:
            sock.close()
            self.running = False
            raise
        sock.listen(8)
        sock.settimeout(1)  # 设置超时以便能响应stop
        self.server_socket = sock
        self.bind_ip, self.bind_port = sock.getsockname()[:2]

        self._thread = threading.Thread(target=self._accept_loop, daemon=True)
        self._thread.start()

        log('[listen] 已绑定 %s:%s（host=%s）' % (self.bind_ip, self.bind_port, self.host))
        if self.host not in ('0.0.0.0', ''):
            log('[listen] 注意：只绑定了 %s，不是所有网卡。若连不上，请把监听地址改成 0.0.0.0。' % self.host)
        return True

    def stop(self):
        """停止监听：关掉监听套接字 + 已接受的连接，并等线程退出，避免端口残留"""
        self.running = False
        sock, self.server_socket = self.server_socket, None
        if sock:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except Exception:
                pass
            try:
                sock.close()
            except Exception:
                pass

        for client in list(self.connected_shells):
            try:
                client.disconnect()
            except Exception:
                pass
        self.connected_shells.clear()

        thread = self._thread
        if thread and thread.is_alive() and thread is not threading.current_thread():
            thread.join(timeout=3)
        self._thread = None
        log('[listen] 监听已停止')

    def _accept_loop(self):
        """接受连接循环"""
        while self.running:
            sock = self.server_socket
            if sock is None:
                break
            try:
                client_sock, addr = sock.accept()
            except socket.timeout:
                continue
            except OSError as e:
                if not self.running:
                    break
                log('[accept] accept 出错: %r（0.2 秒后继续）' % (e,))
                time.sleep(0.2)
                continue

            log('[accept] 来自 %s:%s 的 TCP 连接已建立' % (addr[0], addr[1]))
            thread = threading.Thread(
                target=self._handle_connection,
                args=(client_sock, addr),
                daemon=True
            )
            thread.start()

    def _handle_connection(self, sock, addr):
        """处理单个连接（认证 -> 建立加密通道 -> 等注册包）"""
        try:
            # 注册握手限时 10 秒，避免半开连接一直占着线程
            sock.settimeout(10)
            enable_keepalive(sock)

            first = proto.recv_plain(sock)
            if first is None:
                log('[reject] %s:%s 没有发来握手包（可能是端口探测/误连），已关闭' % addr[:2])
                sock.close()
                return

            if first.get('type') == 'probe':
                # 监听端“自检”用的探针，不注册成 Shell
                proto.send_plain(sock, {'type': 'probe_ack', 'status': 'ok'})
                log('[probe] 自检连接成功 %s:%s' % addr[:2])
                sock.close()
                return

            # ---- 认证 ----
            if self.auth_key:
                if first.get('type') != 'auth':
                    log('[auth-fail] %s:%s reason=no_auth（对方没带认证包，可能是旧客户端）' % addr[:2])
                    sock.close()
                    return
                with self._replay_lock:
                    ok, reason = proto.verify_client_auth(self.auth_key, first, self._replay)
                if not ok:
                    log('[auth-fail] %s:%s reason=%s' % (addr[0], addr[1], reason))
                    sock.close()
                    return
                proto.send_plain(sock, {'type': 'auth_ok',
                                        'proof': proto.server_proof(self.auth_key, first['nonce'])})
                chan = proto.Channel(sock, proto.session_key(self.auth_key, first['nonce']))
                log('[auth] %s:%s 认证通过，通道已加密' % addr[:2])
                info = chan.recv()
            else:
                # 兼容模式：明文注册，且接受任何来源
                if first.get('type') == 'auth':
                    log('[auth-fail] %s:%s 客户端带了密钥，但监听端没有配置 auth_key' % addr[:2])
                    sock.close()
                    return
                info = first
                chan = proto.Channel(sock, None)
                log('[warn] 未启用认证，接受明文连接 %s:%s' % addr[:2])

            if info is None:
                log('[reject] %s:%s 认证后没有发来注册包，已关闭' % addr[:2])
                sock.close()
                return

            if info.get('type') != 'register':
                log('[reject] %s:%s 注册包类型不合法: %r，已关闭' % (addr[0], addr[1], info.get('type')))
                sock.close()
                return

            sock.settimeout(None)  # 之后进入阻塞模式

            from shell_client import ShellClient
            client = ShellClient(chan, addr, info)
            self.connected_shells.append(client)

            log('[online] %s (%s:%s) client=%s target=%s enc=%s' % (
                info.get('hostname', '?'), addr[0], addr[1],
                info.get('client_ver', '?'), info.get('target', '?'),
                'aes-gcm' if chan.encrypted else 'plain'))

            # 通知GUI
            if self.on_shell_connected:
                self.on_shell_connected(client)

        except Exception:
            log('[error] 处理连接 %s:%s 时异常:\n%s' % (addr[0], addr[1], traceback.format_exc()))
            try:
                sock.close()
            except Exception:
                pass

    def get_listener_address(self):
        """获取真实监听地址（0.0.0.0 时显示为 0.0.0.0，代表所有网卡）"""
        ip = self.bind_ip or self.host
        port = self.bind_port or self.port
        return f'{ip}:{port}'

    def describe(self):
        """给界面用的一句话描述"""
        addr = self.get_listener_address()
        if (self.bind_ip or '') in ('0.0.0.0', ''):
            ips = local_bind_addresses()
            hint = ('，本机 IP: ' + ', '.join(ips)) if ips else ''
            return f'{addr}（监听所有网卡{hint}）'
        return f'{addr}（仅该网卡）'
