#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
反向连接链路自检（本机闭环，不需要公网服务器）

它模拟“监听端 + 服务端”两台机器的完整交互，但全部跑在 127.0.0.1 上，
用来证明代码层面的链路是通的。真实双机验证请配合 TEST_PLAN.md 的第 2 节。

覆盖：
  1. 服务端上线（注册包）
  2. 命令下发 / 回显（exec）、当前目录（get_cwd）
  3. 监听端自检探针（probe -> probe_ack）
  4. 监听端重启后，客户端自动回到新监听（证明 stop() 不再留死连接）
  5. 只改 config.json、不改任何代码，客户端目标随之改变（证明地址不再写死在 exe 里）
  6. 端口错误时日志必须写“连接被拒绝”，而不是静默重试

用法：
    python tools/verify_reverse_connection.py
    python tools/verify_reverse_connection.py --port 18080

退出码 0 表示全部通过。
"""

import argparse
import json
import os
import socket
import subprocess
import sys
import time
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLIENT_DIR = os.path.join(ROOT, 'client')
SERVER_DIR = os.path.join(ROOT, 'server')
sys.path.insert(0, CLIENT_DIR)
sys.path.insert(0, SERVER_DIR)

RESULTS = []


def check(name, ok, detail=''):
    RESULTS.append((name, bool(ok)))
    print(('  [PASS] ' if ok else '  [FAIL] ') + name + (('  -> ' + detail) if detail else ''), flush=True)
    return bool(ok)


def free_port():
    s = socket.socket()
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
    s.close()
    return port


def read_since(path, pos):
    try:
        with open(path, 'r', encoding='utf-8', errors='replace') as f:
            f.seek(pos)
            return f.read()
    except Exception:
        return ''


def file_size(path):
    try:
        return os.path.getsize(path)
    except Exception:
        return 0


class ClientProcess:
    """以子进程方式跑 server/reverse_client.py，等价于用户启动服务端"""

    def __init__(self, args):
        self.proc = subprocess.Popen(
            [sys.executable, os.path.join(SERVER_DIR, 'reverse_client.py')] + args,
            cwd=SERVER_DIR,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    def stop(self):
        try:
            self.proc.kill()
            self.proc.wait(timeout=5)
        except Exception:
            pass


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, default=0, help='监听端口（默认随机空闲端口）')
    parser.add_argument('--timeout', type=int, default=15, help='每步等待上限（秒）')
    args = parser.parse_args()

    port = args.port or free_port()
    listener_log = os.path.join(CLIENT_DIR, 'data', 'listener.log')
    client_log = os.path.join(SERVER_DIR, 'reverse_client.log')
    config_file = os.path.join(SERVER_DIR, 'config.json')

    print('=' * 68, flush=True)
    print(' WebShell Manager 反向连接自检', flush=True)
    print(' 项目: %s' % ROOT, flush=True)
    print(' 端口: %d' % port, flush=True)
    print('=' * 68, flush=True)

    # --- 备份现场，避免覆盖用户已有配置/日志 ---
    existed = set()
    for path in (config_file, client_log, listener_log):
        if os.path.exists(path):
            existed.add(path)
            os.replace(path, path + '.verify_prev')
    os.makedirs(os.path.dirname(listener_log), exist_ok=True)
    os.makedirs(SERVER_DIR, exist_ok=True)

    import tcp_server
    from tcp_server import TCPListener

    tcp_server.set_log_path(listener_log)

    events = []
    clients = []
    L3 = None
    try:
        # ================= 1. 监听端启动 =================
        print('\n[1] 启动监听端 0.0.0.0:%d' % port, flush=True)
        L = TCPListener(port=port, host='0.0.0.0', on_shell_connected=events.append)
        L.start()
        check('监听端绑定 0.0.0.0:%d' % port,
              L.bind_ip == '0.0.0.0' and L.bind_port == port, L.get_listener_address())
        print('      ' + L.describe(), flush=True)

        # ================= 2. 服务端上线 =================
        print('\n[2] 启动服务端（配置: 127.0.0.1:%d）' % port, flush=True)
        pos = file_size(client_log)
        c1 = ClientProcess(['--host', '127.0.0.1', '--port', str(port), '--interval', '1'])
        clients.append(c1)

        end = time.time() + args.timeout
        while time.time() < end and not events:
            time.sleep(0.1)
        ok = check('服务端上线（监听端收到注册包）', bool(events),
                   ('来自 %s:%s' % events[0].addr) if events else '超时未收到')

        if ok:
            info = events[0].server_info
            print('      主机名=%s 版本=%s 模式=%s 目标=%s' % (
                info.get('hostname'), info.get('client_ver'),
                info.get('client_mode'), info.get('target')), flush=True)

            # ================= 3. 命令通道 =================
            print('\n[3] 命令通道', flush=True)
            try:
                out = events[0].exec_cmd('echo wsm-verify-ok')
                check('exec 回显正确', 'wsm-verify-ok' in out, repr(out.strip()))
            except Exception as e:
                check('exec 回显正确', False, repr(e))
            try:
                cwd = events[0].get_cwd()
                check('get_cwd 返回有效目录', bool(cwd) and os.path.isdir(cwd), cwd)
            except Exception as e:
                check('get_cwd 返回有效目录', False, repr(e))

            # ================= 4. 探针（界面“监听自检”用的就是它） =================
            print('\n[4] 监听端自检探针', flush=True)
            try:
                s = socket.create_connection(('127.0.0.1', port), timeout=5)
                tcp_server.send_msg(s, {'type': 'probe'})
                ack = tcp_server.recv_msg(s)
                s.close()
                check('probe 收到 probe_ack', bool(ack) and ack.get('type') == 'probe_ack', repr(ack))
            except Exception as e:
                check('probe 收到 probe_ack', False, repr(e))

        # ================= 5. 监听端重启，客户端自动回来 =================
        print('\n[5] 重启监听端（换一个新实例，同端口）', flush=True)
        before = len(events)
        L.stop()
        time.sleep(0.3)
        L2 = TCPListener(port=port, host='0.0.0.0', on_shell_connected=events.append)
        L2.start()
        end = time.time() + max(args.timeout, 20)
        while time.time() < end and len(events) <= before:
            time.sleep(0.1)
        check('客户端自动重连到新监听', len(events) > before,
              '重连 %d 次' % (len(events) - before))
        L2.stop()

        # 停掉旧客户端，后面用全新进程测“改配置”
        for c in clients:
            c.stop()
        clients.clear()
        time.sleep(0.5)

        # ================= 6. 只改 config.json，不改代码 =================
        print('\n[6] 只改 config.json、不改代码（证明地址不是写死的）', flush=True)
        print('    6a. 指向一个关闭的端口 1')
        json.dump({'_note': 'verify', 'listener_host': '127.0.0.1',
                   'listener_port': 1, 'reconnect_interval': 10},
                  open(config_file, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
        pos = file_size(client_log)
        c2 = ClientProcess([])
        clients.append(c2)
        time.sleep(4)
        c2.stop()
        clients.remove(c2)
        text = read_since(client_log, pos)
        check('关闭端口会被明确拒绝并写日志', '连接被拒绝' in text,
              next((ln for ln in text.splitlines() if '连接失败' in ln), '未找到失败日志')[:120])

        print('    6b. 同一份代码，只把 config.json 改成正确端口')
        events.clear()
        L3 = TCPListener(port=port, host='0.0.0.0', on_shell_connected=events.append)
        L3.start()
        json.dump({'_note': 'verify', 'listener_host': '127.0.0.1',
                   'listener_port': port, 'reconnect_interval': 10},
                  open(config_file, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
        pos = file_size(client_log)
        c3 = ClientProcess([])
        clients.append(c3)
        end = time.time() + args.timeout
        while time.time() < end and not events:
            time.sleep(0.1)
        check('改完 config.json 后无需重新打包即可上线', bool(events))
        text = read_since(client_log, pos)
        boot = next((ln for ln in text.splitlines() if '[boot] 目标地址' in ln), '')
        check('启动日志写明目标地址', ('127.0.0.1:%d' % port) in boot, boot.strip()[:120])

        # ================= 7. --check =================
        print('\n[7] --check 连通性自检', flush=True)
        pos = file_size(client_log)
        r = subprocess.run([sys.executable, os.path.join(SERVER_DIR, 'reverse_client.py'),
                            '--check', '--host', '127.0.0.1', '--port', str(port)],
                           cwd=SERVER_DIR, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           timeout=30)
        text = read_since(client_log, pos)
        check('--check 对在线监听端返回成功', r.returncode == 0, 'rc=%d' % r.returncode)
        check('--check 收到 probe_ack', 'probe_ack' in text,
              next((ln for ln in text.splitlines() if '[check]' in ln), '')[:120])

        # ================= 8. 日志完整性 =================
        print('\n[8] 日志', flush=True)
        ltext = read_since(listener_log, 0)
        check('监听端日志含 [listen] 绑定', '[listen] 已绑定 0.0.0.0:%d' % port in ltext)
        check('监听端日志含 [accept]', '[accept]' in ltext)
        check('监听端日志含 [online]', '[online]' in ltext)
        ctext = read_since(client_log, 0)
        check('服务端日志含 [conn] 已上线', '[conn] 已上线' in ctext)

        # ================= 9. 端口占用时给出可读错误 =================
        print('\n[9] 端口被占用时的报错', flush=True)
        bad = TCPListener(port=port, host='0.0.0.0', on_shell_connected=None)
        try:
            bad.start()
            check('重复绑定同端口应失败', False, '竟然绑定成功了')
            bad.stop()
        except OSError as e:
            check('重复绑定同端口给出 OSError', True, str(e)[:80])

    finally:
        for c in clients:
            c.stop()
        if L3 is not None:
            try:
                L3.stop()
            except Exception:
                pass
        # 还原现场
        for path in (config_file, client_log, listener_log):
            prev = path + '.verify_prev'
            if os.path.exists(prev):
                os.replace(prev, path)
            elif path not in existed and os.path.exists(path):
                os.remove(path)

    print('\n' + '=' * 68, flush=True)
    passed = sum(1 for _, ok in RESULTS if ok)
    total = len(RESULTS)
    for name, ok in RESULTS:
        if not ok:
            print('  FAILED: %s' % name, flush=True)
    print(' 结果: %d/%d 通过' % (passed, total), flush=True)
    print('=' * 68, flush=True)
    return 0 if passed == total else 1


if __name__ == '__main__':
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
    except Exception:
        traceback.print_exc()
        sys.exit(2)
