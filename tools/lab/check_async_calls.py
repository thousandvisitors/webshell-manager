# -*- coding: utf-8 -*-
"""
静态检查：所有 run_async(...) 调用点传的参数个数，必须和目标函数签名匹配。

这类 bug 的典型现象就是界面上弹：
    FileManagerTab._do_upload() takes 3 positional arguments but 4 were given
因为 run_async(func, callback, *args) 最终会 func(*args)，多传一个就炸。

用法： python tools/lab/check_async_calls.py
"""
import ast
import inspect
import os
import sys

ROOT = os.environ.get('WSM_ROOT') or os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CLIENT = os.path.join(ROOT, 'client')
sys.path.insert(0, CLIENT)

from shell_client import ShellClient  # noqa: E402

MODULES = ['file_manager_tab', 'terminal_tab', 'main_window']


def load_class(module_name, file_path):
    """导入模块，返回其中定义的类集合"""
    import importlib
    mod = importlib.import_module(module_name)
    return mod


def resolve(cls_mod, node, current_class):
    """把 AST 里的表达式解析成实际的函数对象"""
    if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Attribute):
        # self.client.xxx
        if node.value.attr == 'client':
            return getattr(ShellClient, node.attr, None)
    if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == 'self':
        # self.xxx
        if current_class is not None:
            return getattr(current_class, node.attr, None)
    return None


def expected_args(func):
    """返回 (最少实参数, 最多实参数)，已扣掉 self"""
    sig = inspect.signature(func)
    params = list(sig.parameters.values())[1:]  # 去掉 self
    required = sum(1 for p in params if p.default is inspect.Parameter.empty
                   and p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD))
    total = sum(1 for p in params if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD))
    return required, total


def main():
    problems = []
    checked = 0

    for mod_name in MODULES:
        path = os.path.join(CLIENT, mod_name + '.py')
        if not os.path.exists(path):
            continue
        mod = load_class(mod_name, path)
        tree = ast.parse(open(path, encoding='utf-8-sig').read(), filename=path)

        for cls_node in [n for n in ast.walk(tree) if isinstance(n, ast.ClassDef)]:
            cls_obj = getattr(mod, cls_node.name, None)
            if cls_obj is None:
                continue
            for call in [n for n in ast.walk(cls_node) if isinstance(n, ast.Call)]:
                if not (isinstance(call.func, ast.Name) and call.func.id == 'run_async'):
                    continue
                if len(call.args) < 2:
                    continue
                target_node = call.args[0]
                n_given = len(call.args) - 2          # 去掉 func 和 callback
                func = resolve(cls_obj, target_node, cls_obj)
                checked += 1
                if func is None:
                    problems.append('%s:%d 无法解析目标函数 %s' %
                                    (mod_name, call.lineno, ast.unparse(target_node)))
                    continue
                lo, hi = expected_args(func)
                if not (lo <= n_given <= hi):
                    problems.append(
                        '%s:%d %s 需要 %d~%d 个参数，实际传了 %d 个' %
                        (mod_name, call.lineno,
                         getattr(func, '__qualname__', getattr(func, '__name__', '?')),
                         lo, hi, n_given))

    print('检查了 %d 个 run_async 调用点' % checked)
    if problems:
        print('\n发现 %d 处不匹配：' % len(problems))
        for p in problems:
            print('  - ' + p)
        return 1
    print('全部匹配 ✅')
    return 0


if __name__ == '__main__':
    sys.exit(main())
