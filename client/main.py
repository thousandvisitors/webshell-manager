# -*- coding: utf-8 -*-
"""
WebShell Manager v2.0 - 监听端入口
反向连接架构 - 自动接受服务端连接
仅供授权安全测试与教学使用
"""

import sys
import os
import warnings

warnings.filterwarnings('ignore')

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import urllib3
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

from main_window import MainWindow


def main():
    print('''
+--------------------------------------------------+
|         WebShell Manager v2.0                    |
|         反向连接模式 - 监听端                      |
|         仅供授权安全测试与教学使用                 |
+--------------------------------------------------+

  架构说明:
  - 监听端: 本程序，开启TCP监听(默认端口4444)
  - 服务端: server/reverse_client.py，部署在目标设备
  - 服务端每10秒主动连接监听端
  - 服务端静默运行，不弹出CMD窗口

  启动服务端(在目标设备上):
    双击 server/run_hidden.vbs  (隐藏窗口运行)
    或 python server/reverse_client.py (调试用)

+--------------------------------------------------+
    ''')

    app = MainWindow()
    app.run()


if __name__ == '__main__':
    main()
