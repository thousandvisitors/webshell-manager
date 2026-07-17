# -*- coding: utf-8 -*-
"""
虚拟终端 - 远程命令执行界面
"""

import tkinter as tk
from tkinter import ttk
from theme import COLORS, FONTS


class TerminalTab(ttk.Frame):
    """虚拟终端标签页"""

    def __init__(self, parent, shell_client, status_callback=None):
        super().__init__(parent)
        self.client = shell_client
        self.status_callback = status_callback
        self.cmd_history = []
        self.history_index = -1
        self.current_dir = ''

        self._build_ui()

    def _build_ui(self):
        """构建终端界面"""
        self.configure(style='Terminal.TFrame')

        # --- 顶部工具栏 ---
        toolbar = tk.Frame(self, bg=COLORS['bg_panel'], height=36)
        toolbar.pack(fill='x', side='top')
        toolbar.pack_propagate(False)

        # 当前目录显示
        tk.Label(toolbar, text='目录:', bg=COLORS['bg_panel'],
                 fg=COLORS['text_secondary'], font=FONTS['small']).pack(side='left', padx=(8, 4), pady=6)

        self.dir_var = tk.StringVar(value='(未连接)')
        self.dir_label = tk.Label(toolbar, textvariable=self.dir_var, bg=COLORS['bg_panel'],
                                  fg=COLORS['gold'], font=FONTS['mono_small'], anchor='w')
        self.dir_label.pack(side='left', padx=4, pady=6, fill='x', expand=True)

        # 清屏按钮
        btn_clear = tk.Button(toolbar, text='清屏', command=self._clear,
                              bg=COLORS['bg_card'], fg=COLORS['text_primary'],
                              font=FONTS['small'], relief='flat', cursor='hand2',
                              activebackground=COLORS['bg_hover'], padx=12, pady=2)
        btn_clear.pack(side='right', padx=4, pady=5)

        # --- 终端输出区 ---
        output_frame = tk.Frame(self, bg=COLORS['bg_deep'])
        output_frame.pack(fill='both', expand=True, padx=1, pady=1)

        self.output = tk.Text(output_frame, bg=COLORS['bg_deep'], fg=COLORS['text_primary'],
                              font=FONTS['mono'], relief='flat', wrap='word',
                              state='disabled', insertbackground=COLORS['accent'],
                              selectbackground=COLORS['bg_select'], padx=8, pady=8)
        self.output.pack(side='left', fill='both', expand=True)

        scrollbar = ttk.Scrollbar(output_frame, command=self.output.yview)
        scrollbar.pack(side='right', fill='y')
        self.output.configure(yscrollcommand=scrollbar.set)

        # 配置文本标签样式
        self.output.tag_configure('prompt', foreground=COLORS['accent'], font=FONTS['mono_bold'])
        self.output.tag_configure('output', foreground=COLORS['text_primary'])
        self.output.tag_configure('error', foreground=COLORS['error'])
        self.output.tag_configure('info', foreground=COLORS['gold'])
        self.output.tag_configure('success', foreground=COLORS['success'])

        # --- 命令输入区 ---
        input_frame = tk.Frame(self, bg=COLORS['bg_panel'], height=34)
        input_frame.pack(fill='x', side='bottom')
        input_frame.pack_propagate(False)

        tk.Label(input_frame, text='>', bg=COLORS['bg_panel'],
                 fg=COLORS['accent'], font=FONTS['mono_bold']).pack(side='left', padx=(8, 4), pady=4)

        self.cmd_entry = tk.Entry(input_frame, bg=COLORS['bg_input'],
                                  fg=COLORS['text_primary'], font=FONTS['mono'],
                                  relief='flat', insertbackground=COLORS['accent'],
                                  bd=0)
        self.cmd_entry.pack(side='left', fill='x', expand=True, padx=4, pady=6)
        self.cmd_entry.bind('<Return>', self._on_enter)
        self.cmd_entry.bind('<Up>', self._on_up)
        self.cmd_entry.bind('<Down>', self._on_down)

    def on_connect(self, server_info):
        """连接成功后初始化"""
        cwd = server_info.get('cwd', '')
        self.current_dir = cwd
        self.dir_var.set(cwd)

        self._append_text('=' * 60 + '\n', 'info')
        self._append_text(f'  连接成功!\n', 'success')
        self._append_text(f'  系统: {server_info.get("php_uname", "unknown")}\n', 'output')
        self._append_text(f'  用户: {server_info.get("whoami", "unknown")}\n', 'output')
        self._append_text(f'  PHP:  {server_info.get("php_ver", "unknown")}\n', 'output')
        self._append_text(f'  目录: {cwd}\n', 'output')
        self._append_text('=' * 60 + '\n\n', 'info')

        self._show_prompt()
        self.cmd_entry.focus_set()

    def _show_prompt(self):
        """显示命令提示符"""
        short_dir = self.current_dir
        if len(short_dir) > 40:
            short_dir = '...' + short_dir[-37:]
        prompt = f'{short_dir} $ '
        self._append_text(prompt, 'prompt')

    def _append_text(self, text, tag='output'):
        """向终端输出文本"""
        self.output.configure(state='normal')
        self.output.insert('end', text, tag)
        self.output.see('end')
        self.output.configure(state='disabled')

    def _clear(self):
        """清屏"""
        self.output.configure(state='normal')
        self.output.delete('1.0', 'end')
        self.output.configure(state='disabled')
        self._show_prompt()

    def _on_enter(self, event):
        """回车执行命令"""
        cmd = self.cmd_entry.get().strip()
        self.cmd_entry.delete(0, 'end')

        if not cmd:
            self._append_text('\n')
            self._show_prompt()
            return

        # 显示输入的命令
        self._append_text(cmd + '\n', 'output')

        # 处理内置命令
        if cmd.lower() in ('exit', 'quit'):
            self._append_text('使用窗口关闭按钮退出\n', 'info')
            self._show_prompt()
            return
        elif cmd.lower() == 'clear' or cmd.lower() == 'cls':
            self._clear()
            return
        elif cmd.lower().startswith('cd '):
            # cd命令在服务端执行，更新本地目录变量
            pass

        # 添加到历史
        self.cmd_history.append(cmd)
        self.history_index = len(self.cmd_history)

        # 显示执行中状态
        self._append_text('(执行中...)\n', 'info')

        # 异步执行
        from shell_client import run_async
        run_async(self.client.exec_cmd, self._on_cmd_done, cmd)

    def _on_cmd_done(self, success, result):
        """命令执行完成回调"""
        # 移除"(执行中...)"提示
        self.output.configure(state='normal')
        # 找到最后一个"(执行中...)"并删除
        content = self.output.get('1.0', 'end')
        idx = content.rfind('(执行中...)')
        if idx >= 0:
            line_start = content.rfind('\n', 0, idx) + 1
            # 计算行号
            line_num = content[:idx].count('\n') + 1
            self.output.delete(f'{line_num}.0', f'{line_num}.end')
        self.output.configure(state='disabled')

        if success:
            output = result.rstrip('\n')
            if output:
                self._append_text(output + '\n', 'output')

            # 尝试更新当前目录
            if self.current_dir:
                from shell_client import run_async
                run_async(self._get_pwd, self._on_pwd_done)
            else:
                self._show_prompt()
        else:
            self._append_text(f'错误: {result}\n', 'error')
            self._show_prompt()

    def _get_pwd(self):
        """获取当前目录（使用专用 get_cwd 接口，不依赖 cmd pwd 命令）"""
        return self.client.get_cwd().strip()

    def _on_pwd_done(self, success, result):
        """获取目录回调"""
        if success and result:
            self.current_dir = result.replace('\\', '/').strip()
            self.dir_var.set(self.current_dir)
        self._show_prompt()

    def _on_up(self, event):
        """上箭头浏览历史命令"""
        if not self.cmd_history:
            return
        if self.history_index > 0:
            self.history_index -= 1
            self.cmd_entry.delete(0, 'end')
            self.cmd_entry.insert(0, self.cmd_history[self.history_index])

    def _on_down(self, event):
        """下箭头浏览历史命令"""
        if not self.cmd_history:
            return
        if self.history_index < len(self.cmd_history) - 1:
            self.history_index += 1
            self.cmd_entry.delete(0, 'end')
            self.cmd_entry.insert(0, self.cmd_history[self.history_index])
        else:
            self.history_index = len(self.cmd_history)
            self.cmd_entry.delete(0, 'end')
