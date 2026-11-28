# -*- coding: utf-8 -*-
"""
配置管理 - 监听端配置持久化
"""

import json
import os
import sys

# PyInstaller 打包后 __file__ 指向临时解压目录，需要用 sys.executable 定位真实路径
if getattr(sys, 'frozen', False):
    _BASE_DIR = os.path.dirname(os.path.dirname(sys.executable))
else:
    _BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

CONFIG_DIR = os.path.join(_BASE_DIR, 'data')
CONFIG_FILE = os.path.join(CONFIG_DIR, 'config.json')

DEFAULT_CONFIG = {
    'listener_port': 4444,
    'listener_host': '0.0.0.0',
    'auth_key': '',
}


def ensure_config():
    """确保配置目录和文件存在"""
    if not os.path.exists(CONFIG_DIR):
        os.makedirs(CONFIG_DIR, exist_ok=True)
    if not os.path.exists(CONFIG_FILE):
        save_config(DEFAULT_CONFIG)


def load_config():
    """加载配置"""
    ensure_config()
    try:
        # utf-8-sig：兼容带 BOM 的 UTF-8（Windows 记事本/PowerShell 5.1 常见）
        with open(CONFIG_FILE, 'r', encoding='utf-8-sig') as f:
            cfg = json.load(f)
            # 合并默认值
            merged = {**DEFAULT_CONFIG, **cfg}
            return merged
    except (json.JSONDecodeError, FileNotFoundError):
        return DEFAULT_CONFIG.copy()


def save_config(cfg):
    """保存配置"""
    os.makedirs(CONFIG_DIR, exist_ok=True)
    with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
