"""模板列表 API（公开接口，前端模板选择卡片用）。"""

from fastapi import APIRouter

from app.templates_def import all_templates

router = APIRouter(prefix="/api/templates", tags=["templates"])


@router.get("")
def list_templates():
    """返回全部模板的 id/名称/配色（缩略图用配色渲染示意）。"""
    return [{"id": t.id, "name": t.name, "colors": t.colors} for t in all_templates()]
