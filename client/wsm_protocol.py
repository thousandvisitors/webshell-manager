# -*- coding: utf-8 -*-
"""
WSM 协议层 v3：注册认证 + 可选 AES-GCM 会话加密

设计目标（对应安全评估 F1/F2/F3）：
  F1 客户端不认监听端  -> 监听端回 auth_ok + proof，客户端校验失败就断开
  F2 监听端不认客户端  -> 注册前必须 HMAC 挑战应答，失败记 [auth-fail] 并断开
  F3 明文可嗅探/篡改    -> 认证后用会话密钥做 AES-GCM，帧自带完整性

兼容性：
  - 两端 auth_key 都为空时，退化为 v2 明文协议（仅限隔离实验环境，监听端会告警）
  - 一端有 key、另一端没有 -> 认证失败，不会静默降级

注意：本文件在 client/ 与 server/ 各有一份，内容必须完全一致。
      tools/lab/run_all_checks.py 会校验两份的哈希。
"""

import hashlib
import hmac
import json
import os
import secrets
import struct
import time

try:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    HAVE_CRYPTO = True
except Exception:          # 没装 cryptography 也能用认证，只是不加密
    AESGCM = None
    HAVE_CRYPTO = False

PROTO = 3
MAX_FRAME = 64 * 1024 * 1024
AUTH_SKEW = 300            # 允许的时间偏差(秒)
COUNTER_WINDOW = 1024      # 重放窗口（按 nonce 计数）


# ---------------- 基础 ----------------

def recvall(sock, n):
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


def send_frame(sock, payload: bytes):
    sock.sendall(struct.pack('>I', len(payload)) + payload)


def recv_frame(sock):
    raw_len = recvall(sock, 4)
    if not raw_len:
        return None
    n = struct.unpack('>I', raw_len)[0]
    if n <= 0 or n > MAX_FRAME:
        return None
    return recvall(sock, n)


def send_plain(sock, obj):
    send_frame(sock, json.dumps(obj).encode('utf-8'))


def recv_plain(sock):
    data = recv_frame(sock)
    if data is None:
        return None
    try:
        return json.loads(data.decode('utf-8', errors='replace'))
    except Exception:
        return None


# ---------------- 认证 ----------------

def _psk(key_hex: str) -> bytes:
    return bytes.fromhex(key_hex)


def client_auth_fields(key_hex: str) -> dict:
    """客户端发出的认证包（不含主机信息，避免元数据泄露）"""
    nonce = secrets.token_hex(16)
    ts = int(time.time())
    mac = hmac.new(_psk(key_hex), ('register|%s|%d' % (nonce, ts)).encode(),
                   hashlib.sha256).hexdigest()
    return {'type': 'auth', 'proto': PROTO, 'nonce': nonce, 'ts': ts, 'mac': mac}


def verify_client_auth(key_hex: str, msg: dict, replay: set, now=None) -> tuple:
    """监听端校验客户端认证包，返回 (ok, reason)"""
    if not isinstance(msg, dict) or msg.get('type') != 'auth':
        return False, 'bad_type'
    nonce, ts, mac = msg.get('nonce'), msg.get('ts'), msg.get('mac')
    if not (isinstance(nonce, str) and isinstance(ts, int) and isinstance(mac, str)):
        return False, 'bad_fields'
    now = int(now or time.time())
    if abs(now - ts) > AUTH_SKEW:
        return False, 'stale'
    if nonce in replay:
        return False, 'replay'
    expect = hmac.new(_psk(key_hex), ('register|%s|%d' % (nonce, ts)).encode(),
                      hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expect, mac):
        return False, 'bad_mac'
    replay.add(nonce)
    if len(replay) > COUNTER_WINDOW:
        replay.clear()          # 简单容量控制；旧 nonce 已随时间戳过期
    return True, 'ok'


def server_proof(key_hex: str, nonce: str) -> str:
    """监听端证明自己也有 key（解决 F1）"""
    return hmac.new(_psk(key_hex), ('ok|%s' % nonce).encode(), hashlib.sha256).hexdigest()


def verify_server_proof(key_hex: str, nonce: str, proof: str) -> bool:
    return isinstance(proof, str) and hmac.compare_digest(server_proof(key_hex, nonce), proof)


def session_key(key_hex: str, nonce: str) -> bytes:
    return hmac.new(_psk(key_hex), ('session|%s' % nonce).encode(), hashlib.sha256).digest()


# ---------------- 通道 ----------------

class Channel:
    """认证后的消息通道。key 为 None 时退化为明文 JSON（仅兼容旧配置）。"""

    def __init__(self, sock, key=None):
        self.sock = sock
        if key and not HAVE_CRYPTO:
            raise RuntimeError('配置了 auth_key 但本机缺少 cryptography，无法建立加密通道')
        self._aes = AESGCM(key) if key else None
        self._send_seq = 0
        self._recv_seq = 0

    @property
    def encrypted(self):
        return self._aes is not None

    def send(self, obj):
        raw = json.dumps(obj).encode('utf-8')
        if self._aes:
            ctr = struct.pack('>IQ', 0, self._send_seq)
            self._send_seq += 1
            raw = ctr + self._aes.encrypt(ctr, raw, None)
        send_frame(self.sock, raw)

    def recv(self):
        data = recv_frame(self.sock)
        if data is None:
            return None
        if self._aes:
            if len(data) < 13:
                return None
            ctr, body = data[:12], data[12:]
            seq = struct.unpack('>Q', ctr[4:])[0]
            if seq != self._recv_seq:      # 重放/乱序直接丢弃
                return None
            self._recv_seq += 1
            try:
                data = self._aes.decrypt(ctr, body, None)
            except Exception:
                return None
        try:
            return json.loads(data.decode('utf-8', errors='replace'))
        except Exception:
            return None


def fingerprint(key_hex: str) -> str:
    """给界面/日志显示用的短指纹，避免直接打印密钥"""
    if not key_hex:
        return 'none'
    return hashlib.sha256(key_hex.encode()).hexdigest()[:8]


def generate_key() -> str:
    return secrets.token_hex(16)
