"""Pydantic 数据模型：贯穿生成管线的三种结构。

数据流向（自上而下）：
    LLM 输出大纲 Outline ──(批量填充)──> 语义内容 SemanticPage/DeckSemantic
    ──(版式引擎映射坐标)──> DeckJSON（画布编辑 & pptx 导出的唯一数据源）
"""

from typing import Literal

from pydantic import BaseModel, Field

# 7 种版式：封面/目录/章节过渡/要点内容/双栏对比/图文/结尾
Layout = Literal["cover", "toc", "section", "content", "two_col", "image_text", "ending"]


# ---------- LLM 中间产物：大纲（第一次调用产出，页面级规划）----------
class OutlinePage(BaseModel):
    """大纲中的单页规划：什么版式、标题是什么、要讲什么。"""
    layout: Layout
    title: str
    hint: str = ""  # 一句话说明该页要点（30 字内），指导后续填充


class Outline(BaseModel):
    """整份 PPT 的大纲。"""
    title: str = ""
    subtitle: str = ""
    pages: list[OutlinePage] = []


# ---------- LLM 语义内容（第二次调用产出，版式引擎的输入）----------
class SemanticPage(BaseModel):
    """单页的语义内容：注意没有坐标，坐标由版式引擎按模板规则生成。"""
    layout: Layout
    title: str = ""
    bullets: list[str] = []  # 要点列表（每条 ≤60 字，≤6 条，由 prompt 约束）
    image_upload_id: int | None = None  # image_text 页引用的上传图片 id


class DeckSemantic(BaseModel):
    """整份 PPT 的语义内容。"""
    title: str = ""
    subtitle: str = ""
    pages: list[SemanticPage] = []


# ---------- DeckJSON（最终形态：带精确坐标，960x540 画布）----------
class TextStyle(BaseModel):
    """文本元素的样式。"""
    font_size: int = 18
    bold: bool = False
    color: str = "#333333"
    align: Literal["left", "center", "right"] = "left"


class Element(BaseModel):
    """画布上的一个元素（文本框/图片框/装饰形状），坐标基于 960x540 虚拟画布。

    前端画布按此渲染并允许编辑；导出时 pptx 渲染器按同一坐标换算成 EMU，
    两端共用一份数据，保证所见即所得。
    """
    id: str
    type: Literal["text", "image", "shape"]
    x: float = 0
    y: float = 0
    w: float = 100
    h: float = 40

    # type=text 时有效
    text: str | None = None
    style: TextStyle | None = None

    # type=image 时有效：引用 uploads 表的图片 id
    image_upload_id: int | None = None

    # type=shape 时有效：矩形色块或细线（模板装饰）
    shape: Literal["rect", "line"] | None = None
    fill: str | None = None

    # 装饰元素锁定为不可编辑（画布上只显示、不响应选中拖拽）
    locked: bool = False


class Page(BaseModel):
    """一页幻灯片。"""
    id: str
    layout: str
    elements: list[Element] = []


class DeckJSON(BaseModel):
    """一份完整 PPT 的结构化数据（存 decks.deck_json 列）。"""
    version: int = 1
    template_id: str
    pages: list[Page] = []
