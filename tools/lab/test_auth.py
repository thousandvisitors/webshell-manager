# -*- coding: utf-8 -*-
"""认证/加密回归：正确密钥上线、错误密钥被拒、重放被拒、过期时间戳被拒、明文不可读。"""
import os
import sys
import time
import threading
import subprocess
import socket

ROOT = r"C:\Users\hamdongming\Desktop\projects\webshell-manager"
sys.path.insert(0, os.path.join(ROOT, 'client'))
sys.path.insert(0, os.path.join(ROOT, 'server'))
os.chdir(os.path.join(ROOT, 'client'))

import tcp_server
import wsm_protocol as proto
from tcp_server import TCPListener

PORT = 18230
LOG = os.path.join(ROOT, 'data', 'listener_auth.log')
KEY = 'a' * 32
tcp_server.set_log_path(LOG)
os.makedirs(os.path.dirname(LOG), exist_ok=True)
if os.path.exists(LOG):
    os.remove(LOG)

results = []
def ok(name, cond, detail=''):
    results.append(bool(cond))
    print(('  [PASS] ' if cond else '  [FAIL] ') + name + (('  -> ' + str(detail)) if detail else ''), flush=True)

def spawn(key):
    env = dict(os.environ)
    env['WSM_AUTH_KEY'] = key
    return subprocess.Popen(
        [sys.executable, os.path.join(ROOT, 'server', 'reverse_client.py'),
         '--host', '127.0.0.1', '--port', str(PORT), '--interval', '30'],
        cwd=os.path.join(ROOT, 'server'), env=env,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

events = []
L = TCPListener(port=PORT, host='127.0.0.1', on_shell_connected=events.append, auth_key=KEY)
L.start()

print('\n[1] 正确密钥应当上线并加密', flush=True)
p1 = spawn(KEY)
end = time.time() + 12
while time.time() < end and not events:
    time.sleep(0.1)
ok('正确密钥上线', bool(events))
if events:
    ok('通道已加密', events[0].encrypted)
    out = events[0].exec_cmd('echo auth-ok')
    ok('加密通道内命令可用', 'auth-ok' in out, repr(out.strip()))
p1.kill()

print('\n[2] 错误密钥必须被拒', flush=True)
events.clear()
p2 = spawn('b' * 32)
time.sleep(5)
ok('错误密钥没有上线', not events)
log_text = open(LOG, encoding='utf-8').read() if os.path.exists(LOG) else ''
ok('日志记录 auth-fail(bad_mac)', 'reason=bad_mac' in log_text,
   next((l for l in log_text.splitlines() if 'auth-fail' in l), ''))
p2.kill()

print('\n[3] 无密钥客户端连加密监听端必须被拒', flush=True)
events.clear()
p3 = spawn('')
time.sleep(5)
ok('明文客户端没有上线', not events)
p3.kill()

print('\n[4] 协议层：重放 / 过期 / 篡改', flush=True)
replay = set()
msg = proto.client_auth_fields(KEY)
ok('首次认证通过', proto.verify_client_auth(KEY, msg, replay)[0])
ok('同一 nonce 重放被拒', not proto.verify_client_auth(KEY, msg, replay)[0],
   proto.verify_client_auth(KEY, msg, replay)[1])
old = proto.client_auth_fields(KEY)
old['ts'] = old['ts'] - 3600
ok('过期时间戳被拒', not proto.verify_client_auth(KEY, old, set())[0])
tampered = proto.client_auth_fields(KEY)
tampered['mac'] = '0' * 64
ok('篡改 MAC 被拒', not proto.verify_client_auth(KEY, tampered, set())[0])

print('\n[5] 服务器证明（防冒充监听端）', flush=True)
m = proto.client_auth_fields(KEY)
proof = proto.server_proof(KEY, m['nonce'])
ok('正确 proof 通过', proto.verify_server_proof(KEY, m['nonce'], proof))
ok('伪造 proof 失败', not proto.verify_server_proof(KEY, m['nonce'], 'f' * 64))

L.stop()
print('\n结果: %d/%d' % (sum(results), len(results)), flush=True)
sys.exit(0 if all(results) else 1)
