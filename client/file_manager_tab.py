# -*- coding: utf-8 -*-
"""
文件管理器 - 远程文件浏览/上传/下载/编辑/删除
"""

import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from theme import COLORS, FONTS
from shell_client import run_async


class FileManagerTab(ttk.Frame):
    """文件管理器标签页"""

    def __init__(self, parent, shell_client, status_callback=None):
        super().__init__(parent)
        self.client = shell_client
        self.status_callback = status_callback
        self.current_path = ''
        self.parent_path = ''

        self._build_ui()

    def _build_ui(self):
        """构建文件管理界面"""
        self.configure(style='Terminal.TFrame')

        # --- 顶部路径栏 ---
        path_bar = tk.Frame(self, bg=COLORS['bg_panel'], height=36)
        path_bar.pack(fill='x', side='top')
        path_bar.pack_propagate(False)

        # 返回上级
        btn_parent = tk.Button(path_bar, text='\u2191', command=self._go_parent,
                               bg=COLORS['bg_card'], fg=COLORS['accent'],
                               font=FONTS['title'], relief='flat', cursor='hand2',
                               activebackground=COLORS['bg_hover'], padx=12, pady=2,
                               width=3)
        btn_parent.pack(side='left', padx=(4, 2), pady=4)

        # 刷新
        btn_refresh = tk.Button(path_bar, text='\u21bb', command=self._refresh,
                                bg=COLORS['bg_card'], fg=COLORS['accent'],
                                font=FONTS['title'], relief='flat', cursor='hand2',
                                activebackground=COLORS['bg_hover'], padx=12, pady=2,
                                width=3)
        btn_refresh.pack(side='left', padx=2, pady=4)

        # 路径输入框
        self.path_var = tk.StringVar(value='(未连接)')
        path_entry = tk.Entry(path_bar, textvariable=self.path_var,
                              bg=COLORS['bg_input'], fg=COLORS['gold'],
                              font=FONTS['mono_small'], relief='flat',
                              insertbackground=COLORS['accent'], bd=0)
        path_entry.pack(side='left', fill='x', expand=True, padx=4, pady=7)
        path_entry.bind('<Return>', lambda e: self._goto(self.path_var.get()))

        # 上传按钮
        btn_upload = tk.Button(path_bar, text='上传', command=self._upload,
                               bg=COLORS['bg_card'], fg=COLORS['text_primary'],
                               font=FONTS['small'], relief='flat', cursor='hand2',
                               activebackground=COLORS['bg_hover'], padx=12, pady=2)
        btn_upload.pack(side='right', padx=4, pady=5)

        # 新建目录按钮
        btn_mkdir = tk.Button(path_bar, text='新建目录', command=self._mkdir,
                              bg=COLORS['bg_card'], fg=COLORS['text_primary'],
                              font=FONTS['small'], relief='flat', cursor='hand2',
                              activebackground=COLORS['bg_hover'], padx=12, pady=2)
        btn_mkdir.pack(side='right', padx=2, pady=5)

        # --- 文件列表 ---
        list_frame = tk.Frame(self, bg=COLORS['bg_deep'])
        list_frame.pack(fill='both', expand=True, padx=1, pady=1)

        # Treeview样式
        style = ttk.Style()
        style.configure('FileTree.Treeview',
                        background=COLORS['bg_deep'],
                        foreground=COLORS['text_primary'],
                        fieldbackground=COLORS['bg_deep'],
                        borderwidth=0,
                        font=FONTS['small'])
        style.configure('FileTree.Treeview.Heading',
                        background=COLORS['bg_panel'],
                        foreground=COLORS['accent'],
                        font=FONTS['small'],
                        relief='flat')
        style.map('FileTree.Treeview',
                  background=[('selected', COLORS['bg_select'])])

        columns = ('type', 'size', 'perms', 'mtime')
        self.tree = ttk.Treeview(list_frame, columns=columns,
                                 show='tree headings', style='FileTree.Treeview',
                                 selectmode='browse')

        self.tree.heading('#0', text='名称')
        self.tree.heading('type', text='类型')
        self.tree.heading('size', text='大小')
        self.tree.heading('perms', text='权限')
        self.tree.heading('mtime', text='修改时间')

        self.tree.column('#0', width=300, minwidth=150)
        self.tree.column('type', width=60, minwidth=40)
        self.tree.column('size', width=90, minwidth=60)
        self.tree.column('perms', width=70, minwidth=50)
        self.tree.column('mtime', width=150, minwidth=100)

        self.tree.pack(side='left', fill='both', expand=True)

        tree_scroll = ttk.Scrollbar(list_frame, command=self.tree.yview)
        tree_scroll.pack(side='right', fill='y')
        self.tree.configure(yscrollcommand=tree_scroll.set)

        # 事件绑定
        self.tree.bind('<Double-1>', self._on_double_click)
        self.tree.bind('<Button-3>', self._on_right_click)

        # --- 右键菜单 ---
        self.context_menu = tk.Menu(self, tearoff=0, bg=COLORS['bg_card'],
                                    fg=COLORS['text_primary'],
                                    activebackground=COLORS['bg_hover'],
                                    activeforeground=COLORS['accent'],
                                    relief='flat', bd=0)
        self.context_menu.add_command(label='  下载', command=self._download)
        self.context_menu.add_command(label='  编辑', command=self._edit_file)
        self.context_menu.add_command(label='  重命名', command=self._rename)
        self.context_menu.add_separator()
        self.context_menu.add_command(label='  删除', command=self._delete)

    def on_connect(self, server_info):
        """连接成功后加载根目录"""
        self.current_path = server_info.get('cwd', '/')
        self.path_var.set(self.current_path)
        # 先加载盘符列表作为根
        self._load_dir('DRIVES')

    def _set_status(self, text):
        if self.status_callback:
            self.status_callback(text)

    def _load_dir(self, path):
        """加载目录列表"""
        self._set_status(f'正在读取: {path}...')
        run_async(self.client.list_dir, self._on_dir_loaded, path)

    def _on_dir_loaded(self, success, result):
        """目录加载完成"""
        if success:
            if isinstance(result, dict) and result.get('status') == 'ok':
                self.current_path = result.get('path', self.current_path)
                self.parent_path = result.get('parent', '')
                # 显示路径
                if self.current_path == 'DRIVES':
                    self.path_var.set('我的电脑')
                else:
                    self.path_var.set(self.current_path)

                # 清空列表
                for item in self.tree.get_children():
                    self.tree.delete(item)

                # 填充文件列表
                for item in result.get('items', []):
                    name = item['name']
                    ftype = item['type']
                    if ftype == 'drive':
                        icon = '\U0001F4BB'  # 电脑图标
                        size_str = '-'
                        type_str = '驱动器'
                    elif ftype == 'dir':
                        icon = '\U0001F4C1'  # 文件夹图标
                        size_str = '-'
                        type_str = '目录'
                    else:
                        icon = '\U0001F4C4'  # 文件图标
                        size = item.get('size', 0)
                        if size >= 1048576:
                            size_str = f'{size / 1048576:.1f} MB'
                        elif size >= 1024:
                            size_str = f'{size / 1024:.1f} KB'
                        else:
                            size_str = f'{size} B'
                        type_str = '文件'

                    self.tree.insert('', 'end', text=f' {icon} {name}',
                                     values=(type_str, size_str, item.get('perms', ''),
                                             item.get('mtime', '')),
                                     tags=(ftype, name))

                self._set_status(f'已加载: {self.current_path}')
            else:
                self._set_status('加载目录失败')
                messagebox.showerror('错误', result.get('msg', '未知错误') if isinstance(result, dict) else str(result))
        else:
            self._set_status(f'加载失败: {result}')
            messagebox.showerror('连接错误', result)

    def _on_double_click(self, event):
        """双击进入目录/盘符或打开文件"""
        selection = self.tree.selection()
        if not selection:
            return
        item = self.tree.item(selection[0])
        tags = item.get('tags', [])
        name = tags[1] if len(tags) > 1 else ''
        ftype = tags[0] if tags else ''

        if ftype == 'drive':
            # 双击盘符进入该盘根目录
            drive_path = name + '\\'
            self._load_dir(drive_path)
        elif ftype == 'dir':
            if name == '..':
                self._go_parent()
            elif name == '.':
                pass
            elif self.current_path == 'DRIVES':
                # 在DRIVES视图下进入目录（不应该出现，但防御性处理）
                pass
            else:
                new_path = self.current_path.rstrip('/').rstrip('\\') + '/' + name
                self._load_dir(new_path)
        else:
            self._edit_file()

    def _on_right_click(self, event):
        """右键菜单"""
        item = self.tree.identify_row(event.y)
        if item:
            self.tree.selection_set(item)
            self.context_menu.post(event.x_root, event.y_root)

    def _go_parent(self):
        """返回上级目录"""
        if self.parent_path:
            self._load_dir(self.parent_path)

    def _goto(self, path):
        """跳转到指定路径"""
        if not path or path == '(未连接)' or path == '我的电脑':
            self._load_dir('DRIVES')
            return
        path = path.strip()
        # 支持盘符输入如 C:\ C: / D:\
        if len(path) == 2 and path[1] == ':':
            path = path + '\\'
        self._load_dir(path)

    def _refresh(self):
        """刷新当前目录"""
        if self.current_path:
            self._load_dir(self.current_path)

    def _get_selected_path(self):
        """获取选中项的完整路径"""
        selection = self.tree.selection()
        if not selection:
            return None
        item = self.tree.item(selection[0])
        tags = item.get('tags', [])
        if len(tags) < 2:
            return None
        name = tags[1]
        ftype = tags[0]
        # 盘符类型或在DRIVES视图下
        if ftype == 'drive':
            full_path = name + '\\'
        elif self.current_path == 'DRIVES':
            full_path = name + '\\'
        else:
            full_path = self.current_path.rstrip('/').rstrip('\\') + '/' + name
        return full_path, ftype, name

    def _download(self):
        """下载文件"""
        info = self._get_selected_path()
        if not info:
            return
        full_path, ftype, name = info
        if ftype == 'dir':
            messagebox.showwarning('提示', '请选择文件而非目录')
            return

        save_path = filedialog.asksaveasfilename(
            initialfile=name,
            parent=self
        )
        if not save_path:
            return

        self._set_status(f'正在下载: {name}...')
        run_async(self._do_download, self._on_download_done, full_path, save_path)

    def _do_download(self, remote_path, local_path):
        """执行下载"""
        content = self.client.download_file(remote_path)
        with open(local_path, 'wb') as f:
            f.write(content)
        return local_path

    def _on_download_done(self, success, result):
        if success:
            self._set_status(f'下载完成: {result}')
            messagebox.showinfo('成功', f'文件已下载到:\n{result}')
        else:
            self._set_status(f'下载失败: {result}')
            messagebox.showerror('下载失败', result)

    def _upload(self):
        """上传文件"""
        local_path = filedialog.askopenfilename(parent=self)
        if not local_path:
            return

        import os
        filename = os.path.basename(local_path)
        remote_path = self.current_path.rstrip('/') + '/' + filename

        self._set_status(f'正在上传: {filename}...')
        run_async(self._do_upload, self._on_upload_done, local_path, remote_path)

    def _do_upload(self, local_path, remote_path):
        """执行上传（在后台线程里跑，失败要抛异常，回调才知道失败）"""
        with open(local_path, 'rb') as f:
            content = f.read()
        resp = self.client.upload_file(remote_path, content)
        if not isinstance(resp, dict) or resp.get('status') != 'ok':
            raise Exception((resp or {}).get('msg', '上传失败'))
        return remote_path

    def _on_upload_done(self, success, result):
        if success:
            self._set_status('上传成功')
            self._refresh()
        else:
            self._set_status(f'上传失败: {result}')
            messagebox.showerror('上传失败', result)

    def _edit_file(self):
        """编辑文件"""
        info = self._get_selected_path()
        if not info:
            return
        full_path, ftype, name = info
        if ftype == 'dir':
            messagebox.showwarning('提示', '请选择文件而非目录')
            return

        self._set_status(f'正在读取: {name}...')
        run_async(self._do_read, self._on_read_done, full_path, name)

    def _do_read(self, remote_path, name):
        """读取远端文件，返回 (内容, 文件名, 远端路径) —— 与 _on_read_done 的解包顺序一致"""
        return (self.client.read_file(remote_path), name, remote_path)

    def _on_read_done(self, success, result):
        if success:
            # result = (content, name, full_path)
            content, name, full_path = result
            self._open_editor(name, full_path, content)
            self._set_status(f'已加载: {name}')
        else:
            self._set_status(f'读取失败: {result}')
            messagebox.showerror('读取失败', result)

    def _open_editor(self, name, full_path, content):
        """打开文件编辑器窗口"""
        editor = tk.Toplevel(self)
        editor.title(f'编辑 - {name}')
        editor.geometry('700x500')
        editor.configure(bg=COLORS['bg_deep'])
        editor.transient(self)

        # 工具栏
        toolbar = tk.Frame(editor, bg=COLORS['bg_panel'], height=36)
        toolbar.pack(fill='x', side='top')
        toolbar.pack_propagate(False)

        tk.Label(toolbar, text=f' {name}', bg=COLORS['bg_panel'],
                 fg=COLORS['gold'], font=FONTS['mono_small']).pack(side='left', padx=8, pady=8)

        btn_save = tk.Button(toolbar, text='保存', command=lambda: self._save_file(editor, full_path, text_widget),
                             bg=COLORS['bg_card'], fg=COLORS['accent'],
                             font=FONTS['small'], relief='flat', cursor='hand2',
                             activebackground=COLORS['bg_hover'], padx=16, pady=2)
        btn_save.pack(side='right', padx=4, pady=5)

        # 文本编辑区
        text_widget = tk.Text(editor, bg=COLORS['bg_deep'], fg=COLORS['text_primary'],
                              font=FONTS['mono'], relief='flat', wrap='none',
                              insertbackground=COLORS['accent'], padx=8, pady=8,
                              undo=True)
        text_widget.pack(side='left', fill='both', expand=True)

        v_scroll = ttk.Scrollbar(editor, command=text_widget.yview)
        v_scroll.pack(side='right', fill='y')
        text_widget.configure(yscrollcommand=v_scroll.set)

        text_widget.insert('1.0', content)

    def _save_file(self, editor, full_path, text_widget):
        """保存编辑的文件"""
        content = text_widget.get('1.0', 'end-1c')
        self._set_status(f'正在保存: {full_path}...')
        run_async(self._do_save, lambda s, r: self._on_save_done(s, r, editor),
                  full_path, content)

    def _do_save(self, remote_path, content):
        """保存远端文件（失败抛异常，避免界面误报成功）"""
        resp = self.client.save_file(remote_path, content)
        if not isinstance(resp, dict) or resp.get('status') != 'ok':
            raise Exception((resp or {}).get('msg', '保存失败'))
        return remote_path

    def _on_save_done(self, success, result, editor):
        if success:
            self._set_status('保存成功')
            editor.destroy()
            self._refresh()
        else:
            self._set_status(f'保存失败: {result}')
            messagebox.showerror('保存失败', result)

    def _rename(self):
        """重命名"""
        info = self._get_selected_path()
        if not info:
            return
        full_path, ftype, name = info

        dialog = tk.Toplevel(self)
        dialog.title('重命名')
        dialog.geometry('400x120')
        dialog.configure(bg=COLORS['bg_deep'])
        dialog.transient(self)
        dialog.grab_set()

        tk.Label(dialog, text='新名称:', bg=COLORS['bg_deep'],
                 fg=COLORS['text_primary'], font=FONTS['default']).pack(pady=(16, 8))

        entry = tk.Entry(dialog, bg=COLORS['bg_input'], fg=COLORS['text_primary'],
                         font=FONTS['mono'], relief='flat', insertbackground=COLORS['accent'],
                         width=40)
        entry.pack(padx=20, pady=4)
        entry.insert(0, name)
        entry.focus_set()
        entry.select_range(0, 'end')

        def do_rename():
            new_name = entry.get().strip()
            if not new_name or new_name == name:
                dialog.destroy()
                return
            new_path = self.current_path.rstrip('/') + '/' + new_name
            self._set_status(f'正在重命名: {name} -> {new_name}...')
            run_async(self.client.rename_path, lambda s, r: self._on_rename_done(s, r, dialog),
                      full_path, new_path)

        btn = tk.Button(dialog, text='确认', command=do_rename,
                        bg=COLORS['bg_card'], fg=COLORS['accent'],
                        font=FONTS['small'], relief='flat', cursor='hand2',
                        activebackground=COLORS['bg_hover'], padx=20, pady=4)
        btn.pack(pady=8)
        entry.bind('<Return>', lambda e: do_rename())

    def _on_rename_done(self, success, result, dialog):
        if success:
            dialog.destroy()
            self._set_status('重命名成功')
            self._refresh()
        else:
            self._set_status(f'重命名失败: {result}')
            messagebox.showerror('重命名失败', result)

    def _delete(self):
        """删除文件/目录"""
        info = self._get_selected_path()
        if not info:
            return
        full_path, ftype, name = info

        if not messagebox.askyesno('确认删除',
                                    f'确定要删除 {"目录" if ftype == "dir" else "文件"} "{name}" 吗?\n此操作不可撤销!'):
            return

        self._set_status(f'正在删除: {name}...')
        run_async(self.client.delete_path,
                  lambda ok, res: self._on_delete_done(ok, res, name),
                  full_path)

    def _on_delete_done(self, success, result, name):
        if success:
            self._set_status(f'已删除: {name}')
            self._refresh()
        else:
            self._set_status(f'删除失败: {result}')
            messagebox.showerror('删除失败', result)

    def _mkdir(self):
        """新建目录"""
        dialog = tk.Toplevel(self)
        dialog.title('新建目录')
        dialog.geometry('400x120')
        dialog.configure(bg=COLORS['bg_deep'])
        dialog.transient(self)
        dialog.grab_set()

        tk.Label(dialog, text='目录名称:', bg=COLORS['bg_deep'],
                 fg=COLORS['text_primary'], font=FONTS['default']).pack(pady=(16, 8))

        entry = tk.Entry(dialog, bg=COLORS['bg_input'], fg=COLORS['text_primary'],
                         font=FONTS['mono'], relief='flat', insertbackground=COLORS['accent'],
                         width=40)
        entry.pack(padx=20, pady=4)
        entry.focus_set()

        def do_mkdir():
            dir_name = entry.get().strip()
            if not dir_name:
                dialog.destroy()
                return
            new_path = self.current_path.rstrip('/') + '/' + dir_name
            self._set_status(f'正在创建目录: {dir_name}...')
            run_async(self.client.make_dir, lambda s, r: self._on_mkdir_done(s, r, dialog),
                      new_path)

        btn = tk.Button(dialog, text='创建', command=do_mkdir,
                        bg=COLORS['bg_card'], fg=COLORS['accent'],
                        font=FONTS['small'], relief='flat', cursor='hand2',
                        activebackground=COLORS['bg_hover'], padx=20, pady=4)
        btn.pack(pady=8)
        entry.bind('<Return>', lambda e: do_mkdir())

    def _on_mkdir_done(self, success, result, dialog):
        if success:
            dialog.destroy()
            self._set_status('目录创建成功')
            self._refresh()
        else:
            self._set_status(f'创建失败: {result}')
            messagebox.showerror('创建失败', result)
