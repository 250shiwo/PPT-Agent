"""模板框架测试：注册表、7 种版式的布局约束、装饰元素锁定。"""

from app.schemas import SemanticPage
from app.templates_def import get_template
from app.templates_def.base import TemplateDef

# 每次测试都覆盖所有版式，确保模板实现完整
ALL_LAYOUTS = ["cover", "toc", "section", "content", "two_col", "image_text", "ending"]


def test_registry():
    """business_blue 已注册且信息完整。"""
    t = get_template("business_blue")
    assert isinstance(t, TemplateDef)
    assert t.name == "商务蓝"
    assert t.colors.get("primary")


def test_build_elements_all_layouts():
    """7 种版式都能产出元素，且坐标全部落在 960x540 画布内。"""
    t = get_template("business_blue")
    meta = {"sections": ["一", "二"], "index": 0, "total": 10,
            "title": "主标题", "subtitle": "副标题"}
    for layout in ALL_LAYOUTS:
        page = SemanticPage(layout=layout, title="T", bullets=["a" * 5, "b" * 5])
        els = t.build_elements(layout, page, meta)
        assert len(els) >= 1, f"{layout} 版式没有产出元素"
        for el in els:
            assert 0 <= el.x, f"{layout} 元素越界"
            assert el.x + el.w <= 960 + 1e-6, f"{layout} 元素右侧越界: {el.x + el.w}"
            assert 0 <= el.y, f"{layout} 元素越界"
            assert el.y + el.h <= 540 + 1e-6, f"{layout} 元素底部越界: {el.y + el.h}"


def test_decor_shapes_locked():
    """所有装饰 shape 必须锁定（画布上不可被用户拖动/删除）。"""
    t = get_template("business_blue")
    meta = {"sections": ["一"], "title": "T", "subtitle": "S"}
    for layout in ALL_LAYOUTS:
        page = SemanticPage(layout=layout, title="T", bullets=["a"])
        for el in t.build_elements(layout, page, meta):
            if el.type == "shape":
                assert el.locked, f"{layout} 的装饰 shape 未锁定"


def test_content_bullets_capped():
    """content 版式每页最多渲染 6 条要点（超出的丢弃，防溢出）。"""
    t = get_template("business_blue")
    page = SemanticPage(layout="content", title="T", bullets=["点"] * 20)
    els = t.build_elements("content", page, {})
    bullet_els = [e for e in els if e.type == "text" and e.text and e.text.startswith("•")]
    assert len(bullet_els) <= 6


def test_element_ids_unique():
    """同一页内元素 id 不重复（前端渲染 key 依赖唯一性）。"""
    t = get_template("business_blue")
    page = SemanticPage(layout="two_col", title="T", bullets=["a"] * 8)
    els = t.build_elements("two_col", page, {})
    ids = [e.id for e in els]
    assert len(ids) == len(set(ids))


def test_all_four_templates():
    """四套模板全部注册，且每套都能产出封面元素。"""
    from app.templates_def import all_templates
    assert {t.id for t in all_templates()} == {"business_blue", "minimal_bw", "tech_dark", "fresh_edu"}
    for t in all_templates():
        page = SemanticPage(layout="cover", title="T")
        els = t.build_elements("cover", page, {"title": "T"})
        assert els
