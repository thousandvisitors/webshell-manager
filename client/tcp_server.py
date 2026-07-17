# -*- coding: utf-8 -*-
"""
TCP监听服务 - 在控制端运行
自动接受服务端的反向连接，为每个连接创建ShellClient实例
通过回调通知GUI有新Shell上线
"""

import socket
import threading
import struct
import json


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
    data = recvall(sock, msg_len)
    if data is None:
        return None
    return json.loads(data.decode('utf-8', errors='replace'))


class TCPListener:
    """TCP监听器 - 自动接受反向连接"""

    def __init__(self, port=4444, host='0.0.0.0', on_shell_connected=None):
        self.port = port
        self.host = host
        self.on_shell_connected = on_shell_connected
        self.running = False
        self.server_socket = None
        self.connected_shells = []  # 已连接的ShellClient列表

    def start(self):
        """启动监听"""
        self.running = True
        self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.server_socket.bind((self.host, self.port))
        self.server_socket.listen(5)
        self.server_socket.settimeout(1)  # 设置超时以便能响应stop

        thread = threading.Thread(target=self._accept_loop, daemon=True)
        thread.start()
        return True

    def stop(self):
        """停止监听"""
        self.running = False
        if self.server_socket:
            try:
                self.server_socket.close()
            except Exception:
                pass

    def _accept_loop(self):
        """接受连接循环"""
        while self.running:
            try:
                client_sock, addr = self.server_socket.accept()
                client_sock.settimeout(None)  # 阻塞模式等待数据

                # 启动处理线程
                thread = threading.Thread(
                    target=self._handle_connection,
                    args=(client_sock, addr),
                    daemon=True
                )
                thread.start()

            except socket.timeout:
                continue
            except OSError:
                break

    def _handle_connection(self, sock, addr):
        """处理单个连接"""
        try:
            # 等待注册消息
            info = recv_msg(sock)
            if info is None or info.get('type') != 'register':
                sock.close()
                return

            # 创建ShellClient实例
            from shell_client import ShellClient
            client = ShellClient(sock, addr, info)
            self.connected_shells.append(client)

            # 通知GUI
            if self.on_shell_connected:
                self.on_shell_connected(client)

        except Exception:
            try:
                sock.close()
            except Exception:
                pass

    def get_listener_address(self):
        """获取监听地址"""
        try:
            hostname = socket.gethostname()
            local_ip = socket.gethostbyname(hostname)
        except Exception:
            local_ip = '127.0.0.1'
        return f'{local_ip}:{self.port}'
