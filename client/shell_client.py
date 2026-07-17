# -*- coding: utf-8 -*-
"""
ShellClient - TCP通信核心模块
基于反向连接的持久TCP通道，封装所有远程操作
接口与原HTTP版本兼容，terminal_tab和file_manager_tab无需修改
"""

import base64
import threading
import json as json_module
from tcp_server import send_msg, recv_msg


class ShellClient:
    """基于TCP持久连接的Shell客户端"""

    def __init__(self, sock, addr, server_info):
        self.sock = sock
        self.addr = addr
        self.server_info = server_info
        self.encoding = 'UTF-8'
        self._lock = threading.Lock()  # 保证同一连接上命令串行执行
        self._connected = True

    @property
    def is_connected(self):
        return self._connected

    def _send_cmd(self, cmd):
        """发送命令并等待响应"""
        with self._lock:
            try:
                send_msg(self.sock, cmd)
                resp = recv_msg(self.sock)
                if resp is None:
                    self._connected = False
                    raise Exception('连接已断开')
                return resp
            except Exception as e:
                self._connected = False
                raise

    def _b64(self, text):
        return base64.b64encode(text.encode(self.encoding)).decode('ascii')

    def _b64d(self, text):
        return base64.b64decode(text).decode(self.encoding, errors='replace')

    def test_connection(self):
        """返回服务器信息（连接时已有）"""
        return self.server_info

    def exec_cmd(self, cmd):
        """执行系统命令，返回输出字符串"""
        resp = self._send_cmd({
            'action': 'exec',
            'cmd': self._b64(cmd),
        })
        if resp.get('status') == 'ok':
            return resp.get('data', '')
        raise Exception(resp.get('data', resp.get('msg', '执行失败')))

    def list_dir(self, path=''):
        """列出目录内容"""
        resp = self._send_cmd({
            'action': 'ls',
            'path': self._b64(path) if path else '',
        })
        # ls返回的结果直接就是目录结构
        if 'items' in resp:
            return resp
        if resp.get('status') == 'error':
            raise Exception(resp.get('msg', '读取目录失败'))
        return resp

    def download_file(self, path):
        """下载文件，返回bytes"""
        resp = self._send_cmd({
            'action': 'download',
            'path': self._b64(path),
        })
        if resp.get('status') == 'ok':
            return base64.b64decode(resp.get('data', ''))
        raise Exception(resp.get('data', resp.get('msg', '下载失败')))

    def upload_file(self, path, content_bytes):
        """上传文件"""
        content_b64 = base64.b64encode(content_bytes).decode('ascii')
        resp = self._send_cmd({
            'action': 'upload',
            'path': self._b64(path),
            'content': content_b64,
        })
        return resp

    def read_file(self, path):
        """读取文件内容，返回文本"""
        resp = self._send_cmd({
            'action': 'read',
            'path': self._b64(path),
        })
        if resp.get('status') == 'ok':
            return self._b64d(resp.get('data', ''))
        raise Exception(resp.get('data', resp.get('msg', '读取失败')))

    def save_file(self, path, content):
        """保存文件内容"""
        resp = self._send_cmd({
            'action': 'save',
            'path': self._b64(path),
            'content': self._b64(content),
        })
        return resp

    def delete_path(self, path):
        """删除文件或目录"""
        resp = self._send_cmd({
            'action': 'delete',
            'path': self._b64(path),
        })
        if resp.get('status') == 'ok':
            return True
        raise Exception(resp.get('msg', '删除失败'))

    def rename_path(self, old, new):
        """重命名/移动"""
        resp = self._send_cmd({
            'action': 'rename',
            'old': self._b64(old),
            'new': self._b64(new),
        })
        if resp.get('status') == 'ok':
            return True
        raise Exception(resp.get('msg', '重命名失败'))

    def make_dir(self, path):
        """创建目录"""
        resp = self._send_cmd({
            'action': 'mkdir',
            'path': self._b64(path),
        })
        if resp.get('status') == 'ok':
            return True
        raise Exception(resp.get('msg', '创建目录失败'))

    def chmod_path(self, path, mode):
        """修改权限"""
        resp = self._send_cmd({
            'action': 'chmod',
            'path': self._b64(path),
            'mode': mode,
        })
        if resp.get('status') == 'ok':
            return True
        raise Exception(resp.get('msg', 'chmod失败'))

    def get_cwd(self):
        """获取服务端当前工作目录"""
        resp = self._send_cmd({'action': 'get_cwd'})
        if resp.get('status') == 'ok':
            return resp.get('data', '')
        raise Exception(resp.get('msg', '获取目录失败'))

    def list_drives(self):
        """获取所有盘符列表"""
        resp = self._send_cmd({'action': 'list_drives'})
        if resp.get('status') == 'ok':
            return resp.get('drives', [])
        raise Exception(resp.get('msg', '获取盘符失败'))

    def disconnect(self):
        """断开连接"""
        self._connected = False
        try:
            self.sock.close()
        except Exception:
            pass


def run_async(func, callback, *args):
    """
    在后台线程执行操作，完成后回调
    callback(success: bool, result)
    """
    def wrapper():
        try:
            result = func(*args)
            callback(True, result)
        except Exception as e:
            callback(False, str(e))

    t = threading.Thread(target=wrapper, daemon=True)
    t.start()
    return t
