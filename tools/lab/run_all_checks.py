# -*- coding: utf-8 -*-
"""
一键跑全部检查：
  1. 协议文件一致性（client/ 与 server/ 的 wsm_protocol.py 必须字节一致）
  2. 反向连接自检（16 项）
  3. 文件操作回归（14 项）
  4. 认证/加密回归（12 项）
  5. 静态参数检查（run_async 调用点）

用法： python tools/lab/run_all_checks.py [--fast]
"""
import hashlib
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PY = sys.executable


def sh_sha(path):
    return hashlib.sha256(open(path, 'rb').read()).hexdigest()


def run(name, script, args=None):
    path = os.path.join(ROOT, script)
    print('\n===== %s =====' % name, flush=True)
    r = subprocess.run([PY, '-u', '-X', 'utf8', path] + (args or []),
                       cwd=os.path.join(ROOT, 'client'))
    return r.returncode == 0


def main():
    fast = '--fast' in sys.argv
    results = []

    print('===== 0) 协议文件一致性 =====', flush=True)
    a = os.path.join(ROOT, 'client', 'wsm_protocol.py')
    b = os.path.join(ROOT, 'server', 'wsm_protocol.py')
    same = os.path.exists(a) and os.path.exists(b) and sh_sha(a) == sh_sha(b)
    print(('  [PASS] ' if same else '  [FAIL] ') + 'client/ 与 server/ 的 wsm_protocol.py 一致',
          flush=True)
    if not same:
        print('    client: %s\n    server: %s' % (sh_sha(a) if os.path.exists(a) else 'missing',
                                                  sh_sha(b) if os.path.exists(b) else 'missing'))
    results.append(('协议一致性', same))

    results.append(('反向连接', run('1) 反向连接自检', 'tools/verify_reverse_connection.py')))
    results.append(('文件操作', run('2) 文件操作', 'tools/lab/test_file_ops.py')))
    results.append(('认证加密', run('3) 认证/加密', 'tools/lab/test_auth.py')))
    results.append(('静态检查', run('4) 静态参数', 'tools/lab/check_async_calls.py')))

    print('\n' + '=' * 44)
    for name, ok in results:
        print('  %-10s %s' % (name, 'PASS' if ok else 'FAIL'))
    print('=' * 44)
    return 0 if all(ok for _, ok in results) else 1


if __name__ == '__main__':
    sys.exit(main())
