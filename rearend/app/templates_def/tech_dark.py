"""科技风模板：深色背景 + 高亮青色，适合技术/产品类 PPT。"""

from dataclasses import dataclass

from app.templates_def.base import TemplateDef


@dataclass
class TechDark(TemplateDef):
    """科技风。深色模板：bg_full=True，每页先垫全屏背景色块。"""

    def __post_init__(self):
        # dataclass 继承时在初始化后统一设置风格参数
        self.id = "tech_dark"
        self.name = "科技风"
        self.colors = {
            "primary": "#E8F1FF",   # 近白浅蓝（深底上的标题色）
            "accent": "#00D4FF",    # 亮青（强调/装饰）
            "text": "#C9D6E3",      # 正文浅灰蓝
            "muted": "#7A8CA0",     # 次要文字
            "bg": "#0B1220",        # 深色页面背景
            "on_primary": "#0B1220",
        }
        self.cover_band_h = 16
        self.bg_full = True
