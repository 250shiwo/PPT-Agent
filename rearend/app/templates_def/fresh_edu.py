"""清新教育模板：绿色主调 + 暖橙强调，适合课件/培训类 PPT。"""

from dataclasses import dataclass

from app.templates_def.base import TemplateDef


@dataclass
class FreshEdu(TemplateDef):
    """清新教育。只需覆盖配色，布局算法全部继承自基类。"""

    def __post_init__(self):
        # dataclass 继承时在初始化后统一设置风格参数
        self.id = "fresh_edu"
        self.name = "清新教育"
        self.colors = {
            "primary": "#1F7A5C",   # 教育绿
            "accent": "#FFB84D",    # 暖橙（强调/装饰）
            "text": "#4A4A4A",
            "muted": "#9AA5A0",
            "bg": "#FDFDF8",        # 米白
            "on_primary": "#FFFFFF",
        }
        self.cover_band_h = 10
