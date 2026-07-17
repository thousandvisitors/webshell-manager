# -*- coding: utf-8 -*-
"""
主窗口 - WebShell Manager 监听端主界面
自动接受反向连接，实时显示上线Shell
"""

import tkinter as tk
from tkinter import ttk, messagebox
from theme import COLORS, FONTS, SIZES
from config import load_config, save_config
from tcp_server import TCPListener
from shell_client import ShellClient, run_async
from terminal_tab import TerminalTab
from file_manager_tab import FileManagerTab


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

        # 初始化
        self._init_styles()
        self._build_menu()
        self._build_ui()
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

        tk.Label(status_bar, text='WebShell Manager v2.0 | 反向连接模式 | 仅供授权安全测试',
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
            on_shell_connected=self._on_shell_connected
        )

        try:
            self.listener.start()
            addr = self.listener.get_listener_address()
            self.listener_status.set(f' 监听中: {addr}')
            self.status_dot.config(fg=COLORS['success'])
            self._set_status(f'监听已启动 - {addr} | 等待Shell上线...')
        except Exception as e:
            self.listener_status.set(f' 监听失败: {e}')
            self.status_dot.config(fg=COLORS['error'])
            self._set_status(f'监听启动失败: {e}')

    def _restart_listener(self):
        """重启监听"""
        if self.listener:
            self.listener.stop()
        self._start_listener()
        self._set_status('监听已重启')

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
        """新Shell上线回调（在TCP线程中调用，需转发到主线程）"""
        self.root.after(0, lambda: self._add_shell_to_list(client))

    def _add_shell_to_list(self, client):
        """将新上线的Shell添加到列表"""
        info = client.server_info
        hostname = info.get('hostname', 'unknown')
        addr = f'{client.addr[0]}:{client.addr[1]}'

        index = len(self.shells)
        self.shells.append(client)

        self.shell_tree.insert('', 'end', iid=str(index),
                               text=f' {hostname}',
                               values=(addr,),
                               tags=(str(index),))

        self.count_var.set(str(len(self.shells)))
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
            self.shell_tree.set(str(index), 'addr', '已断开')
            self._set_status(f'已断开Shell #{index}')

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
        tk.Label(about, text='Version 2.0 - 反向连接模式', bg=COLORS['bg_deep'],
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
