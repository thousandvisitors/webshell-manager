# -*- coding: utf-8 -*-
"""
主窗口 - WebShell Manager 监听端主界面
自动接受反向连接，实时显示上线Shell
"""

import os
import socket
import subprocess
import sys
import tkinter as tk
from tkinter import ttk, messagebox

import ui_queue
import wsm_protocol as proto
from theme import COLORS, FONTS, SIZES
from config import load_config, save_config, CONFIG_DIR, CONFIG_FILE
from tcp_server import TCPListener, set_log_path, log as tcp_log
from shell_client import ShellClient, run_async
from terminal_tab import TerminalTab
from file_manager_tab import FileManagerTab


def platform_windows():
    return sys.platform.startswith('win')


def local_ips():
    from tcp_server import local_bind_addresses
    return local_bind_addresses()


class MainWindow:
    """主窗口 - 监听端"""

    def __init__(self):
        self.root = tk.Tk()
        self.root.title('WebShell Manager - 监听端')
        self.root.geometry(f'{SIZES["window_width"]}x{SIZES["window_height"]}')
        self.root.minsize(900, 600)

        # 配置
        self.config = load_config()
        self.shells = []       # 已连接的ShellClient列表
        self.active_index = -1

        # TCP监听器
        self.listener = None

        # 日志（排查“客户端连不上/连上不显示”时先看这里）
        self.log_file = os.path.join(CONFIG_DIR, 'listener.log')
        set_log_path(self.log_file)

        # 初始化
        self._init_styles()
        self._build_menu()
        self._build_ui()
        ui_queue.start(self.root)   # 主线程启动的轮询泵，后台线程只往队列里投递
        self._start_listener()

        # 窗口关闭时清理
        self.root.protocol('WM_DELETE_WINDOW', self._on_close)

    def _init_styles(self):
        """初始化ttk样式"""
        style = ttk.Style()
        style.theme_use('clam')
        style.configure('Terminal.TFrame', background=COLORS['bg_deep'])
        style.configure('TNotebook', background=COLORS['bg_deep'], borderwidth=0)
        style.configure('TNotebook.Tab',
                        background=COLORS['bg_panel'],
                        foreground=COLORS['text_secondary'],
                        padding=[16, 8],
                        font=FONTS['default'])
        style.map('TNotebook.Tab',
                  background=[('selected', COLORS['bg_card'])],
                  foreground=[('selected', COLORS['accent'])])
        style.configure('TScrollbar',
                        background=COLORS['bg_panel'],
                        troughcolor=COLORS['bg_deep'],
                        borderwidth=0,
                        arrowcolor=COLORS['text_secondary'])

    def _build_menu(self):
        """构建菜单栏"""
        menubar = tk.Menu(self.root, bg=COLORS['bg_panel'], fg=COLORS['text_primary'],
                          activebackground=COLORS['bg_hover'], activeforeground=COLORS['accent'],
                          relief='flat', bd=0, font=FONTS['default'])

        # 监听菜单
        listen_menu = tk.Menu(menubar, tearoff=0, bg=COLORS['bg_panel'], fg=COLORS['text_primary'],
                             activebackground=COLORS['bg_hover'], activeforeground=COLORS['accent'],
                             relief='flat', bd=0, font=FONTS['default'])
        listen_menu.add_command(label='重启监听', command=self._restart_listener)
        listen_menu.add_command(label='修改监听端口', command=self._change_port)
        listen_menu.add_separator()
        listen_menu.add_command(label='退出', command=self._on_close)
        menubar.add_cascade(label='监听', menu=listen_menu)

        # 诊断菜单
        diag_menu = tk.Menu(menubar, tearoff=0, bg=COLORS['bg_panel'], fg=COLORS['text_primary'],
                            activebackground=COLORS['bg_hover'], activeforeground=COLORS['accent'],
                            relief='flat', bd=0, font=FONTS['default'])
        diag_menu.add_command(label='监听自检', command=self._self_test)
        diag_menu.add_command(label='认证密钥…', command=self._manage_auth_key)
        diag_menu.add_command(label='打开日志目录', command=self._open_log_dir)
        diag_menu.add_command(label='复制监听信息', command=self._copy_listener_info)
        menubar.add_cascade(label='诊断', menu=diag_menu)

        # 帮助菜单
        help_menu = tk.Menu(menubar, tearoff=0, bg=COLORS['bg_panel'], fg=COLORS['text_primary'],
                           activebackground=COLORS['bg_hover'], activeforeground=COLORS['accent'],
                           relief='flat', bd=0, font=FONTS['default'])
        help_menu.add_command(label='关于', command=self._show_about)
        menubar.add_cascade(label='帮助', menu=help_menu)

        self.root.configure(menu=menubar)

    def _build_ui(self):
        """构建主界面"""
        self.root.configure(bg=COLORS['bg_deep'])

        main = tk.Frame(self.root, bg=COLORS['bg_deep'])
        main.pack(fill='both', expand=True)

        # --- 左侧Shell列表面板 ---
        left_panel = tk.Frame(main, bg=COLORS['bg_panel'], width=SIZES['shell_panel_width'])
        left_panel.pack(side='left', fill='y')
        left_panel.pack_propagate(False)

        # 面板标题
        header = tk.Frame(left_panel, bg=COLORS['bg_panel'], height=40)
        header.pack(fill='x')
        header.pack_propagate(False)

        tk.Label(header, text=' 在线Shell', bg=COLORS['bg_panel'],
                 fg=COLORS['accent'], font=FONTS['title'], anchor='w').pack(
            side='left', padx=12, pady=8)

        # Shell计数
        self.count_var = tk.StringVar(value='0')
        tk.Label(header, textvariable=self.count_var, bg=COLORS['bg_panel'],
                 fg=COLORS['text_secondary'], font=FONTS['small']).pack(
            side='right', padx=12, pady=10)

        # Shell列表
        list_style = ttk.Style()
        list_style.configure('ShellList.Treeview',
                             background=COLORS['bg_panel'],
                             foreground=COLORS['text_primary'],
                             fieldbackground=COLORS['bg_panel'],
                             borderwidth=0,
                             font=FONTS['default'],
                             rowheight=32)
        list_style.configure('ShellList.Treeview.Heading',
                             background=COLORS['bg_panel'],
                             foreground=COLORS['accent'],
                             font=FONTS['small'],
                             relief='flat')
        list_style.map('ShellList.Treeview',
                       background=[('selected', COLORS['bg_select'])],
                       foreground=[('selected', COLORS['accent'])])

        self.shell_tree = ttk.Treeview(left_panel, columns=('addr',),
                                       show='tree headings', style='ShellList.Treeview',
                                       selectmode='browse')
        self.shell_tree.heading('#0', text='主机名')
        self.shell_tree.heading('addr', text='地址')
        self.shell_tree.column('#0', width=160)
        self.shell_tree.column('addr', width=100, anchor='center')

        self.shell_tree.pack(side='top', fill='both', expand=True)

        self.shell_tree.bind('<Double-1>', self._on_shell_double_click)
        self.shell_tree.bind('<Button-3>', self._on_shell_right_click)

        # 右键菜单
        self.shell_menu = tk.Menu(self.root, tearoff=0, bg=COLORS['bg_card'],
                                  fg=COLORS['text_primary'],
                                  activebackground=COLORS['bg_hover'],
                                  activeforeground=COLORS['accent'],
                                  relief='flat', bd=0, font=FONTS['default'])
        self.shell_menu.add_command(label='  连接', command=self._connect_selected)
        self.shell_menu.add_command(label='  断开', command=self._disconnect_shell)

        # 监听状态指示
        self.listener_status = tk.StringVar(value=' 监听中...')
        listener_bar = tk.Frame(left_panel, bg=COLORS['bg_panel'], height=28)
        listener_bar.pack(side='bottom', fill='x')
        listener_bar.pack_propagate(False)

        self.status_dot = tk.Label(listener_bar, text='\u25cf', bg=COLORS['bg_panel'],
                                   fg=COLORS['success'], font=('default', 10))
        self.status_dot.pack(side='left', padx=(8, 4), pady=4)

        tk.Label(listener_bar, textvariable=self.listener_status, bg=COLORS['bg_panel'],
                 fg=COLORS['text_secondary'], font=FONTS['small'], anchor='w').pack(
            side='left', pady=4)

        # --- 右侧工作区 ---
        right_panel = tk.Frame(main, bg=COLORS['bg_deep'])
        right_panel.pack(side='left', fill='both', expand=True)

        # 服务器信息栏
        info_bar = tk.Frame(right_panel, bg=COLORS['bg_panel'], height=40)
        info_bar.pack(fill='x')
        info_bar.pack_propagate(False)

        self.info_label = tk.Label(info_bar, text=' 等待Shell上线...', bg=COLORS['bg_panel'],
                                   fg=COLORS['text_secondary'], font=FONTS['small'], anchor='w')
        self.info_label.pack(side='left', padx=12, pady=10)

        self.info_os = tk.Label(info_bar, text='', bg=COLORS['bg_panel'],
                                fg=COLORS['gold'], font=FONTS['mono_small'])
        self.info_os.pack(side='right', padx=12, pady=10)

        # Notebook
        self.notebook = ttk.Notebook(right_panel)
        self.notebook.pack(fill='both', expand=True, padx=1, pady=1)

        self.terminal_tab = None
        self.file_tab = None
        self._create_placeholder_tabs()

        # --- 底部状态栏 ---
        status_bar = tk.Frame(self.root, bg=COLORS['bg_panel'], height=SIZES['status_height'])
        status_bar.pack(side='bottom', fill='x')
        status_bar.pack_propagate(False)

        self.status_var = tk.StringVar(value='就绪')
        tk.Label(status_bar, textvariable=self.status_var, bg=COLORS['bg_panel'],
                 fg=COLORS['text_secondary'], font=FONTS['small'], anchor='w').pack(
            side='left', padx=12, pady=4)

        tk.Label(status_bar, text='WebShell Manager v2.2 | 反向连接模式 | 仅供授权安全测试',
                 bg=COLORS['bg_panel'], fg=COLORS['text_dim'], font=FONTS['small']).pack(
            side='right', padx=12, pady=4)

    def _create_placeholder_tabs(self):
        """创建占位标签页"""
        terminal_frame = ttk.Frame(self.notebook)
        self.notebook.add(terminal_frame, text='  虚拟终端  ')

        file_frame = ttk.Frame(self.notebook)
        self.notebook.add(file_frame, text='  文件管理  ')

        for frame in [terminal_frame, file_frame]:
            tk.Label(frame, text='等待Shell上线后自动激活',
                     bg=COLORS['bg_deep'], fg=COLORS['text_dim'],
                     font=FONTS['title']).pack(expand=True)

        self.placeholder_terminal = terminal_frame
        self.placeholder_file = file_frame

    def _recreate_tabs_with_client(self, client):
        """用实际的客户端重建标签页"""
        if self.placeholder_terminal:
            self.notebook.forget(self.placeholder_terminal)
            self.placeholder_terminal.destroy()
            self.placeholder_terminal = None
        if self.placeholder_file:
            self.notebook.forget(self.placeholder_file)
            self.placeholder_file.destroy()
            self.placeholder_file = None

        if self.terminal_tab:
            self.notebook.forget(self.terminal_tab)
            self.terminal_tab.destroy()
        if self.file_tab:
            self.notebook.forget(self.file_tab)
            self.file_tab.destroy()

        self.terminal_tab = TerminalTab(self.notebook, client, self._set_status)
        self.notebook.add(self.terminal_tab, text='  虚拟终端  ')

        self.file_tab = FileManagerTab(self.notebook, client, self._set_status)
        self.notebook.add(self.file_tab, text='  文件管理  ')

    def _set_status(self, text):
        """更新状态栏"""
        self.status_var.set(text)
        self.root.update_idletasks()

    # ============== 监听器管理 ==============

    def _start_listener(self):
        """启动TCP监听"""
        port = self.config.get('listener_port', 4444)
        host = self.config.get('listener_host', '0.0.0.0')

        self.listener = TCPListener(
            port=port,
            host=host,
            on_shell_connected=self._on_shell_connected,
            auth_key=self.config.get('auth_key', '')
        )

        try:
            self.listener.start()
            addr = self.listener.get_listener_address()
            self.listener_status.set(f' 监听中: {addr}')
            self.status_dot.config(fg=COLORS['success'])
            tcp_log('[gui] %s' % self.listener.describe())
            if self.listener.auth_key:
                tcp_log('[auth] 已启用认证，密钥指纹 %s' % proto.fingerprint(self.listener.auth_key))
                self._set_status(f'监听已启动 - {self.listener.describe()} | 已启用认证 | 等待Shell上线...')
            else:
                tcp_log('[warn] 未配置 auth_key：接受任何来源的明文连接')
                self._set_status('⚠ 未启用认证（data/config.json 的 auth_key 为空）：'
                                 '任何能连上该端口的人都能接入。建议设置 auth_key，两端一致。')
        except Exception as e:
            tcp_log('[gui] 监听启动失败: %r' % (e,))
            self.listener_status.set(f' 监听失败: {e}')
            self.status_dot.config(fg=COLORS['error'])
            self._set_status(f'监听启动失败: {e}')

    def _restart_listener(self):
        """重启监听（清掉旧连接和旧列表，避免重连后残留死条目）"""
        if self.listener:
            self.listener.stop()
            self.listener = None
        self._clear_shells()
        self._start_listener()
        if self.listener:
            self._set_status(f'监听已重启 - {self.listener.get_listener_address()} | 等待Shell上线...')

    def _clear_shells(self):
        """清空 Shell 列表与右侧标签页"""
        for shell in self.shells:
            try:
                shell.disconnect()
            except Exception:
                pass
        self.shells = []
        self.active_index = -1
        try:
            self.shell_tree.delete(*self.shell_tree.get_children())
        except Exception:
            pass
        self.count_var.set('0')
        self.info_label.config(text=' 等待Shell上线...', fg=COLORS['text_secondary'])
        self.info_os.config(text='')
        self._reset_tabs()

    def _reset_tabs(self):
        """把右侧两个标签页恢复成占位状态"""
        for attr in ('terminal_tab', 'file_tab',
                     'placeholder_terminal', 'placeholder_file'):
            tab = getattr(self, attr, None)
            if tab is not None:
                try:
                    self.notebook.forget(tab)
                    tab.destroy()
                except Exception:
                    pass
                setattr(self, attr, None)
        self._create_placeholder_tabs()

    def _change_port(self):
        """修改监听端口"""
        dialog = tk.Toplevel(self.root)
        dialog.title('修改监听端口')
        dialog.geometry('350x150')
        dialog.configure(bg=COLORS['bg_deep'])
        dialog.transient(self.root)
        dialog.grab_set()

        tk.Label(dialog, text='监听端口:', bg=COLORS['bg_deep'],
                 fg=COLORS['text_primary'], font=FONTS['default']).pack(pady=(20, 8))

        entry = tk.Entry(dialog, bg=COLORS['bg_input'], fg=COLORS['text_primary'],
                         font=FONTS['mono'], relief='flat', insertbackground=COLORS['accent'],
                         width=20, justify='center')
        entry.pack(pady=4)
        entry.insert(0, str(self.config.get('listener_port', 4444)))
        entry.focus_set()
        entry.select_range(0, 'end')

        def apply_port():
            try:
                port = int(entry.get().strip())
                if port < 1 or port > 65535:
                    messagebox.showwarning('提示', '端口范围: 1-65535', parent=dialog)
                    return
                self.config['listener_port'] = port
                save_config(self.config)
                dialog.destroy()
                self._restart_listener()
            except ValueError:
                messagebox.showwarning('提示', '请输入有效数字', parent=dialog)

        tk.Button(dialog, text='应用并重启', command=apply_port,
                  bg=COLORS['accent'], fg=COLORS['bg_deep'],
                  font=FONTS['default'], relief='flat', cursor='hand2',
                  activebackground=COLORS['accent_dim'], padx=20, pady=6).pack(pady=12)
        entry.bind('<Return>', lambda e: apply_port())

    # ============== Shell连接管理 ==============

    def _on_shell_connected(self, client):
        """新Shell上线回调（在TCP线程中调用）——只投递，绝不直接碰Tk控件"""
        ui_queue.post(self._add_shell_to_list, client)

    def _refresh_shell_tree(self):
        """按 self.shells 重建左侧列表，保证序号和 iid 一致"""
        try:
            self.shell_tree.delete(*self.shell_tree.get_children())
        except Exception:
            pass
        for i, client in enumerate(self.shells):
            info = client.server_info
            addr = f'{client.addr[0]}:{client.addr[1]}' if client.is_connected else '已断开'
            self.shell_tree.insert('', 'end', iid=str(i),
                                   text=f' {info.get("hostname", "unknown")}',
                                   values=(addr,),
                                   tags=(str(i),))
        self.count_var.set(str(len(self.shells)))

    def _add_shell_to_list(self, client):
        """将新上线的Shell添加到列表"""
        # 先清掉已经断开的旧条目（重连时不会堆一堆死连接）
        self.shells = [c for c in self.shells if c.is_connected]
        self.shells.append(client)
        self._refresh_shell_tree()

        info = client.server_info
        hostname = info.get('hostname', 'unknown')
        addr = f'{client.addr[0]}:{client.addr[1]}'
        self._set_status(f'新Shell上线: {hostname} ({addr}) | 共 {len(self.shells)} 个连接')

        # 如果是第一个Shell，自动连接
        if len(self.shells) == 1:
            self._connect_shell(0)

    def _connect_selected(self):
        """连接选中的Shell"""
        selection = self.shell_tree.selection()
        if not selection:
            messagebox.showwarning('提示', '请先选择一个Shell')
            return
        index = int(selection[0])
        self._connect_shell(index)

    def _on_shell_double_click(self, event):
        """双击Shell连接"""
        selection = self.shell_tree.selection()
        if selection:
            self._connect_shell(int(selection[0]))

    def _on_shell_right_click(self, event):
        """右键菜单"""
        item = self.shell_tree.identify_row(event.y)
        if item:
            self.shell_tree.selection_set(item)
            self.shell_menu.post(event.x_root, event.y_root)

    def _connect_shell(self, index):
        """激活指定Shell的终端和文件管理"""
        if index < 0 or index >= len(self.shells):
            return

        client = self.shells[index]
        if not client.is_connected:
            messagebox.showwarning('提示', '该Shell已断开连接')
            return

        self.active_index = index
        info = client.server_info

        # 更新列表选中状态
        self.shell_tree.selection_set(str(index))

        # 更新信息栏
        hostname = info.get('hostname', 'unknown')
        whoami = info.get('whoami', '?')
        addr = f'{client.addr[0]}:{client.addr[1]}'
        self.info_label.config(
            text=f' {whoami}@{hostname} ({addr})',
            fg=COLORS['success'])
        self.info_os.config(text=f'{info.get("os", "?")} | {info.get("php_uname", "")}')

        # 重建标签页
        self._recreate_tabs_with_client(client)

        # 通知标签页
        self.terminal_tab.on_connect(info)
        self.file_tab.on_connect(info)

        self._set_status(f'已激活: {hostname} ({addr})')

    def _disconnect_shell(self):
        """断开选中的Shell"""
        selection = self.shell_tree.selection()
        if not selection:
            messagebox.showwarning('提示', '请先选择一个Shell')
            return
        index = int(selection[0])
        if index < len(self.shells):
            self.shells[index].disconnect()
            self._refresh_shell_tree()
            self._set_status(f'已断开Shell #{index}')

    # ============== 诊断 ==============

    def _self_test(self):
        """本机回环自检：验证监听端口真的能 accept（不依赖服务端）"""
        if not self.listener or not self.listener.running:
            messagebox.showerror('自检', '监听未启动，请先检查监听状态')
            return
        port = self.listener.bind_port or self.listener.port
        sock = None
        try:
            sock = socket.create_connection(('127.0.0.1', port), timeout=5)
            proto.send_plain(sock, {'type': 'probe'})
            ack = proto.recv_plain(sock)
        except Exception as e:
            messagebox.showerror('自检', f'连接 127.0.0.1:{port} 失败：\n{e}')
            return
        finally:
            if sock:
                try:
                    sock.close()
                except Exception:
                    pass

        if ack and ack.get('type') == 'probe_ack':
            messagebox.showinfo(
                '自检',
                f'监听正常：127.0.0.1:{port} 可以接受连接。\n\n'
                f'如果服务端仍不上线，问题就在服务端一侧：\n'
                f'1) 服务端 exe/脚本 旁边的 config.json 里 listener_host 是否为公网 IP\n'
                f'2) 看服务端目录下的 reverse_client.log，里面会写失败原因\n'
                f'3) 服务端连不上时会提示 拒绝/超时/解析失败')
        else:
            messagebox.showwarning('自检', f'能连上 127.0.0.1:{port}，但没有收到应答：{ack!r}')

    def _manage_auth_key(self):
        """生成/更换认证密钥（解决“任何能连上端口的人都能接入”）"""
        key = self.config.get('auth_key', '')
        if key:
            keep = messagebox.askyesno(
                '认证密钥',
                '当前已启用认证。\n\n密钥指纹: %s\n密钥:\n%s\n\n'
                '要生成一个新密钥吗？\n（生成后旧客户端会连不上，需要把新密钥写进服务端 config.json）'
                % (proto.fingerprint(key), key))
            if not keep:
                return
        new_key = proto.generate_key()
        self.config['auth_key'] = new_key
        save_config(self.config)
        self._restart_listener()
        messagebox.showinfo(
            '认证密钥已生成',
            '请把下面这行加到服务端的 config.json 里（两端的值必须完全一致）：\n\n'
            '"auth_key": "%s"\n\n'
            '然后重启服务端。\n\n'
            '配置文件: %s' % (new_key, CONFIG_FILE))

    def _open_log_dir(self):
        """打开日志目录"""
        try:
            os.makedirs(CONFIG_DIR, exist_ok=True)
            if platform_windows():
                os.startfile(CONFIG_DIR)
            else:
                subprocess.Popen(['xdg-open', CONFIG_DIR])
        except Exception as e:
            messagebox.showerror('打开失败', f'{e}\n\n日志目录：{CONFIG_DIR}')

    def _copy_listener_info(self):
        """把监听信息复制到剪贴板，方便发给别人排查"""
        lines = [
            'WebShell Manager - 监听端信息',
            f'监听地址: {self.listener.get_listener_address() if self.listener else "未启动"}',
            f'配置: host={self.config.get("listener_host")} port={self.config.get("listener_port")}',
            f'认证: {"启用 指纹 " + proto.fingerprint(self.config.get("auth_key", "")) if self.config.get("auth_key") else "未启用"}',
            f'本机 IPv4: {", ".join(local_ips()) or "(取不到)"}',
            f'日志: {self.log_file}',
        ]
        self.root.clipboard_clear()
        self.root.clipboard_append('\n'.join(lines))
        self._set_status('监听信息已复制到剪贴板')

    def _show_about(self):
        """关于对话框"""
        about = tk.Toplevel(self.root)
        about.title('关于')
        about.geometry('420x340')
        about.configure(bg=COLORS['bg_deep'])
        about.transient(self.root)
        about.grab_set()

        tk.Label(about, text='WebShell Manager', bg=COLORS['bg_deep'],
                 fg=COLORS['accent'], font=('Microsoft YaHei UI', 16, 'bold')).pack(pady=(24, 8))
        tk.Label(about, text='Version 2.2 - 反向连接模式', bg=COLORS['bg_deep'],
                 fg=COLORS['text_secondary'], font=FONTS['default']).pack(pady=2)

        sep = tk.Frame(about, bg=COLORS['border'], height=1, width=320)
        sep.pack(pady=12)

        info_text = (
            '网络安全实验工具 - 反向连接架构\n\n'
            '工作原理:\n'
            '1. 监听端开启TCP监听(默认端口4444)\n'
            '2. 服务端每10秒主动连接监听端\n'
            '3. 监听端自动接受连接并管理\n'
            '4. 通过持久TCP通道下发命令\n\n'
            '服务端静默运行，不弹出CMD窗口\n\n'
            '仅供授权安全测试与教学使用'
        )
        tk.Label(about, text=info_text, bg=COLORS['bg_deep'],
                 fg=COLORS['text_primary'], font=FONTS['default'],
                 justify='left').pack(pady=8, padx=30)

        tk.Button(about, text='关闭', command=about.destroy,
                  bg=COLORS['bg_card'], fg=COLORS['accent'],
                  font=FONTS['default'], relief='flat', cursor='hand2',
                  activebackground=COLORS['bg_hover'], padx=24, pady=6).pack(pady=8)

    def _on_close(self):
        """窗口关闭"""
        if self.listener:
            self.listener.stop()
        for shell in self.shells:
            try:
                shell.disconnect()
            except Exception:
                pass
        self.root.destroy()

    def run(self):
        """启动主循环"""
        self.root.mainloop()
