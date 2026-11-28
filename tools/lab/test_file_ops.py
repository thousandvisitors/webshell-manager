# -*- coding: utf-8 -*-
"""
文件管理功能回归：起真实的监听端 + 服务端，把“上传/下载/读取/保存/删除/重命名/新建目录”
全部跑一遍，直接调用 FileManagerTab 里的实际方法（不经过 Tk 界面）。

用法： python tools/lab/test_file_ops.py
"""
import os
import sys
import tempfile
import threading
import time
import types

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'client'))
sys.path.insert(0, os.path.join(ROOT, 'server'))
os.chdir(os.path.join(ROOT, 'client'))

import tcp_server
from tcp_server import TCPListener
from shell_client import ShellClient
from file_manager_tab import FileManagerTab

RESULTS = []


def check(name, ok, detail=''):
    RESULTS.append((name, ok))
    print(('  [PASS] ' if ok else '  [FAIL] ') + name + (('  -> ' + str(detail)) if detail else ''), flush=True)


def main():
    port = 18200
    log = os.path.join(ROOT, 'data', 'listener_test.log')
    tcp_server.set_log_path(log)
    os.makedirs(os.path.dirname(log), exist_ok=True)

    events = []
    L = TCPListener(port=port, host='0.0.0.0', on_shell_connected=events.append)
    L.start()

    import reverse_client as rc
    threading.Thread(target=lambda: rc.main(['--host', '127.0.0.1', '--port', str(port),
                                            '--interval', '1']), daemon=True).start()

    end = time.time() + 10
    while time.time() < end and not events:
        time.sleep(0.1)
    if not events:
        print('服务端没有上线，测试中止')
        return 1

    client = events[0]
    stub = types.SimpleNamespace(client=client)

    tmp = tempfile.mkdtemp(prefix='wsm_ops_')
    remote_dir = os.path.join(tmp, 'remote')
    os.makedirs(remote_dir, exist_ok=True)
    remote_file = os.path.join(remote_dir, 'uploaded.bin').replace('\\', '/')

    print('\n[1] 新建目录（走 client.make_dir）')
    try:
        check('mkdir', client.make_dir(remote_dir.replace('\\', '/')) is True)
    except Exception as e:
        check('mkdir', False, e)

    print('\n[2] 上传（FileManagerTab._do_upload）')
    local_src = os.path.join(tmp, 'source.bin')
    payload = os.urandom(4096) + '中文内容'.encode('utf-8')
    with open(local_src, 'wb') as f:
        f.write(payload)
    try:
        ret = FileManagerTab._do_upload(stub, local_src, remote_file)
        check('upload 返回远端路径', ret == remote_file, ret)
        check('远端文件已生成', os.path.exists(remote_file),
              os.path.getsize(remote_file) if os.path.exists(remote_file) else 'missing')
    except Exception as e:
        check('upload', False, e)

    print('\n[3] 下载（FileManagerTab._do_download）')
    local_dst = os.path.join(tmp, 'downloaded.bin')
    try:
        out = FileManagerTab._do_download(stub, remote_file, local_dst)
        got = open(local_dst, 'rb').read()
        check('download 落盘', os.path.exists(out))
        check('内容一致', got == payload, '%d vs %d 字节' % (len(got), len(payload)))
    except Exception as e:
        check('download', False, e)

    print('\n[4] 读取（FileManagerTab._do_read）')
    text_file = os.path.join(remote_dir, 'note.txt').replace('\\', '/')
    try:
        FileManagerTab._do_save(stub, text_file, '第一行\n第二行\n')
        content, name, path = FileManagerTab._do_read(stub, text_file, 'note.txt')
        check('read 返回三元组', path == text_file and name == 'note.txt', (name, path))
        check('read 内容正确', '第一行' in content and '第二行' in content, repr(content[:20]))
    except Exception as e:
        check('read', False, e)

    print('\n[5] 保存（FileManagerTab._do_save）')
    try:
        FileManagerTab._do_save(stub, text_file, 'overwritten')
        check('save 生效', open(text_file, encoding='utf-8').read() == 'overwritten')
    except Exception as e:
        check('save', False, e)

    print('\n[6] 重命名')
    renamed = os.path.join(remote_dir, 'renamed.txt').replace('\\', '/')
    try:
        check('rename', client.rename_path(text_file, renamed) is True)
        check('新名字存在', os.path.exists(renamed))
    except Exception as e:
        check('rename', False, e)

    print('\n[7] 删除')
    try:
        check('delete', client.delete_path(renamed) is True)
        check('已删除', not os.path.exists(renamed))
    except Exception as e:
        check('delete', False, e)

    print('\n[8] 失败路径必须报错，而不是假装成功')
    try:
        FileManagerTab._do_upload(stub, local_src, 'Z:/不存在的盘/x.bin')
        check('非法路径应抛异常', False, '居然没抛')
    except Exception as e:
        check('非法路径应抛异常', True, str(e)[:60])

    print('\n[9] 列表')
    try:
        listing = client.list_dir(remote_dir.replace('\\', '/'))
        names = [i['name'] for i in listing.get('items', [])]
        check('list_dir 返回 items', isinstance(listing.get('items'), list), names)
    except Exception as e:
        check('list_dir', False, e)

    client.disconnect()
    L.stop()

    passed = sum(1 for _, ok in RESULTS if ok)
    print('\n结果: %d/%d 通过' % (passed, len(RESULTS)))
    return 0 if passed == len(RESULTS) else 1


if __name__ == '__main__':
    sys.exit(main())
