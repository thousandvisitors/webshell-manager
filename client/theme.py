# -*- coding: utf-8 -*-
"""
UI主题配置 - 明日方舟风格暗色科幻界面
"""

# ============== 色彩体系 ==============
COLORS = {
    # 背景层
    'bg_deep':      '#0A1628',   # 深空蓝主背景
    'bg_panel':     '#112237',   # 面板背景
    'bg_card':      '#1A2D47',   # 卡片背景
    'bg_hover':     '#1E3A5F',   # 悬停高亮
    'bg_select':    '#2A4A6B',   # 选中高亮
    'bg_input':     '#0D1F35',   # 输入框背景

    # 文字层
    'text_primary': '#E0E0E0',   # 主文字
    'text_secondary':'#8899AA',   # 次要文字
    'text_dim':     '#5A6B7C',   # 暗淡文字

    # 强调色
    'accent':       '#4FC3F7',   # 冰蓝强调
    'accent_dim':   '#2A7BA8',   # 暗化强调
    'gold':         '#FFD700',   # 金色点缀

    # 状态色
    'success':      '#4CAF50',   # 成功绿
    'error':        '#F44336',   # 错误红
    'warning':      '#FF9800',   # 警告橙
    'info':         '#4FC3F7',   # 信息蓝

    # 边框
    'border':       '#1E3A5F',   # 边框色
    'border_dim':   '#15293F',   # 暗边框
}

# ============== 字体配置 ==============
FONTS = {
    'default':      ('Microsoft YaHei UI', 10),
    'small':        ('Microsoft YaHei UI', 9),
    'title':        ('Microsoft YaHei UI', 12, 'bold'),
    'mono':         ('Cascadia Code', 10),
    'mono_small':   ('Cascadia Code', 9),
    'mono_bold':    ('Cascadia Code', 10, 'bold'),
}

# ============== 尺寸 ==============
SIZES = {
    'window_width':     1200,
    'window_height':    750,
    'shell_panel_width': 280,
    'status_height':    28,
    'padding':          8,
    'padding_small':    4,
}
