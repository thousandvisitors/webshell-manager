# -*- coding: utf-8 -*-
"""
旧版 exe 取证工具：它到底连哪个地址？

在指定端口上各起一个监听，然后运行你手上的 exe，看它连到哪个端口、
有没有写日志、是否根本没起来。用来复现 Theync 的现象，也用来做新旧对照。

用法：
    python tools/lab/probe_old_exe.py --exe "D:\\aiproject\\webshell-manager\\server\\reverse_client.exe"
    python tools/lab/probe_old_exe.py --exe ... --ports 4444,8080 --wait 25

判定：
    CONNECTS_<port>  只连了这个端口
    NO_CONNECTION    完全没连接（可能被杀软干掉，或目标不可达）
    EXE_DIED         进程启动即退出（看退出码）
"""

import argparse
import os
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'client'))

import tcp_server
from tcp_server import TCPListener


def kill_tree(proc):
    """PyInstaller onefile 是“引导进程 + 子进程”，必须杀整棵树"""
    try:
        if os.name == 'nt':
            subprocess.run(['taskkill', '/PID', str(proc.pid), '/T', '/F'],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
        else:
            proc.kill()
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--exe', required=True, help='要观察的 exe / 脚本')
    ap.add_argument('--ports', default='4444,8080', help='各起一个监听的端口，逗号分隔')
    ap.add_argument('--wait', type=int, default=25, help='最多观察多少秒')
    args = ap.parse_args()

    exe = os.path.abspath(args.exe)
    if not os.path.exists(exe):
        print('找不到文件: %s' % exe)
        return 2
    ports = [int(x) for x in args.ports.split(',') if x.strip()]
    exe_dir = os.path.dirname(exe)

    # 日志放临时目录，不污染被观察的 exe 所在目录
    log_path = os.path.join(tempfile.gettempdir(), 'wsm_probe_listener.log')
    tcp_server.set_log_path(log_path)
    if os.path.exists(log_path):
        os.remove(log_path)

    before = set(os.listdir(exe_dir))
    hits = {p: [] for p in ports}
    listeners = []

    print('=' * 60)
    print('exe : %s' % exe)
    print('大小: %.2f MB   修改时间: %s' % (
        os.path.getsize(exe) / 1024 / 1024,
        time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(os.path.getmtime(exe)))))
    print('监听: %s' % ports)
    print('=' * 60)

    for port in ports:
        def cb(client, _p=port):
            hits[_p].append(client)
            print('  [HIT] 端口 %d <- %s (%s)' % (_p, client.server_info.get('hostname'), client.addr), flush=True)
        try:
            L = TCPListener(port=port, host='0.0.0.0', on_shell_connected=cb)
            L.start()
            listeners.append(L)
        except OSError as e:
            print('  端口 %d 无法监听（可能被占用）: %s' % (port, e))

    proc = subprocess.Popen([exe], cwd=exe_dir, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print('已启动 pid=%d，观察 %d 秒...' % (proc.pid, args.wait), flush=True)

    died = None
    end = time.time() + args.wait
    while time.time() < end:
        if proc.poll() is not None:
            died = proc.returncode
            time.sleep(1)   # 给最后的连接一点落地时间
            break
        if any(hits.values()):
            time.sleep(1.5)  # 再多等一会，看会不会连第二个端口
            break
        time.sleep(0.2)

    try:
        kill_tree(proc)
    except Exception:
        pass
    for L in listeners:
        L.stop()

    hit_ports = [p for p in ports if hits[p]]
    print('\n--- 结果 ---')
    for p in ports:
        print('  端口 %d: %d 个连接' % (p, len(hits[p])))
    print('  进程退出码: %s' % (died if died is not None else '仍在运行（被工具结束）'))

    new_files = sorted(set(os.listdir(exe_dir)) - before)
    print('  exe 目录新增文件: %s' % (new_files or '无（说明它不写日志）'))

    if died is not None and not hit_ports:
        verdict = 'EXE_DIED'
    elif not hit_ports:
        verdict = 'NO_CONNECTION'
    elif len(hit_ports) == 1:
        verdict = 'CONNECTS_%d' % hit_ports[0]
    else:
        verdict = 'MULTI_' + '_'.join(str(p) for p in hit_ports)

    print('\n  VERDICT: %s' % verdict)
    if log_path and os.path.exists(log_path):
        print('\n--- 监听端日志 ---')
        for line in open(log_path, encoding='utf-8', errors='replace').read().splitlines()[-10:]:
            print('  ' + line)
    return 0


if __name__ == '__main__':
    sys.exit(main())
