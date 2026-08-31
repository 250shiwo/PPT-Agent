"""模板注册表：所有可用模板在此注册，get_template 按 id 取用。

新增模板只需三步：
    1. 在 templates_def/ 下新建文件，继承 TemplateDef 配好配色
    2. import 进本文件
    3. 调用 register() 注册
"""

from app.templates_def.base import CANVAS_H, CANVAS_W, TemplateDef  # noqa: F401
from app.templates_def.business_blue import BusinessBlue

_REGISTRY: dict[str, TemplateDef] = {}


def register(t: TemplateDef) -> TemplateDef:
    """注册模板（同 id 后注册的覆盖先注册的，方便测试替换）。"""
    _REGISTRY[t.id] = t
    return t


def get_template(template_id: str) -> TemplateDef | None:
    """按 id 取模板，不存在返回 None。"""
    return _REGISTRY.get(template_id)


def all_templates() -> list[TemplateDef]:
    """全部已注册模板（模板列表接口用）。"""
    return list(_REGISTRY.values())


# ---------- 默认注册 ----------
register(BusinessBlue(id="business_blue", name="商务蓝"))
