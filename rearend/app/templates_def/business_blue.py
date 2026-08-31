"""商务蓝模板：稳重专业，适合汇报/方案类 PPT。"""

from dataclasses import dataclass

from app.templates_def.base import TemplateDef


@dataclass
class BusinessBlue(TemplateDef):
    """商务蓝。只需覆盖配色，布局算法全部继承自基类。"""

    def __post_init__(self):
        # dataclass 继承时在初始化后统一设置风格参数
        self.id = "business_blue"
        self.name = "商务蓝"
        self.colors = {
            "primary": "#1A2B4C",   # 深海军蓝
            "accent": "#2F6FED",    # 亮蓝（强调/装饰）
            "text": "#333333",      # 正文深灰
            "muted": "#8A94A6",     # 副标题灰蓝
            "bg": "#FFFFFF",
            "on_primary": "#FFFFFF",
        }
        self.fonts = {"title": "微软雅黑", "body": "微软雅黑"}
