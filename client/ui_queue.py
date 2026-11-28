# -*- coding: utf-8 -*-
"""线程 → Tk 主线程 的安全投递队列

Tkinter 不是线程安全的：控件的创建/修改必须发生在主线程。
后台线程（TCP 接受、命令收发）只能把回调塞进队列，
由主线程的轮询循环取出来执行。

旧版直接在 TCP 线程里调用 root.after(...)，在 Tk 主循环没有处于
分发状态时（刚启动、弹窗阻塞等）会抛
    RuntimeError: main thread is not in main loop
异常被 _handle_connection 的 except 吞掉，连接随即被关闭，
表现就是：客户端明明连上了，界面却一直“等待Shell上线”。
"""

import queue
import traceback

_queue = queue.Queue()
_started = False


def post(func, *args, **kwargs):
    """从任意线程投递一个要在主线程执行的调用"""
    _queue.put((func, args, kwargs))


def drain():
    """把排队的回调在主线程里执行掉（主线程调用）"""
    while True:
        try:
            func, args, kwargs = _queue.get_nowait()
        except queue.Empty:
            return
        try:
            func(*args, **kwargs)
        except Exception:
            traceback.print_exc()


def start(root, interval_ms=50):
    """在主线程调用一次，启动轮询泵"""
    global _started
    if _started:
        return
    _started = True

    def _tick():
        drain()
        root.after(interval_ms, _tick)

    root.after(interval_ms, _tick)
