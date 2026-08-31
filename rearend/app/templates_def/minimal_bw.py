"""极简黑白模板：无彩色干扰，适合设计/学术类 PPT。"""

from dataclasses import dataclass

from app.templates_def.base import TemplateDef


@dataclass
class MinimalBW(TemplateDef):
    """极简黑白。只需覆盖配色，布局算法全部继承自基类。"""

    def __post_init__(self):
        # dataclass 继承时在初始化后统一设置风格参数
        self.id = "minimal_bw"
        self.name = "极简黑白"
        self.colors = {
            "primary": "#111111",
            "accent": "#111111",
            "text": "#333333",
            "muted": "#999999",
            "bg": "#FFFFFF",
            "on_primary": "#FFFFFF",
        }
        self.cover_band_h = 4  # 更细的装饰带
        self.section_number = False  # 不显示 01/02 编号
