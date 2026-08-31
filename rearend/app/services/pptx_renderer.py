"""pptx 渲染器：DeckJSON -> .pptx 文件。

坐标系换算：
    虚拟画布 960x540  →  幻灯片 13.333 x 7.5 英寸（16:9）
    1 虚拟单位 = (13.333/960) 英寸（宽）或 (7.5/540) 英寸（高）

渲染顺序（图层从底到顶）：装饰 shape → 图片 → 文本。
与前端画布的元素数组顺序解耦，保证文字永远在最上层可读。
"""

import tempfile
from pathlib import Path
from typing import Callable

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN
from pptx.util import Emu, Inches, Pt

from app.schemas import DeckJSON, Element
from app.templates_def import get_template

IN = 914400  # 1 英寸 = 914400 EMU（python-pptx 内部单位）
SLIDE_W_IN, SLIDE_H_IN = 13.333, 7.5  # 16:9 幻灯片尺寸（英寸）

# 文本对齐映射
_ALIGN = {"left": PP_ALIGN.LEFT, "center": PP_ALIGN.CENTER, "right": PP_ALIGN.RIGHT}


def _sx(v: float) -> Emu:
    """虚拟画布 x 坐标 -> EMU。"""
    return Emu(int(v / 960 * SLIDE_W_IN * IN))


def _sy(v: float) -> Emu:
    """虚拟画布 y 坐标 -> EMU。"""
    return Emu(int(v / 540 * SLIDE_H_IN * IN))


def _rgb(hex_color: str) -> RGBColor:
    """'#1A2B4C' -> RGBColor（pptx 要求是纯 16 进制串）。"""
    return RGBColor.from_string(hex_color.lstrip("#").upper())


def _fit_crop(src: str, ratio_w: float, ratio_h: float) -> str:
    """按目标宽高比居中裁剪图片，返回临时 JPEG 路径。

    目标框 370x330 这类比例与原图不一致时，裁掉多余部分而不是拉伸变形。
    """
    im = Image.open(src).convert("RGB")
    tw, th = im.size
    target = ratio_w / ratio_h
    cur = tw / th
    if cur > target:  # 原图太宽 -> 左右居中裁
        nw = int(th * target)
        x = (tw - nw) // 2
        im = im.crop((x, 0, x + nw, th))
    elif cur < target:  # 原图太高 -> 上下居中裁
        nh = int(tw / target)
        y = (th - nh) // 2
        im = im.crop((0, y, tw, y + nh))
    tmp = tempfile.NamedTemporaryFile(suffix=".jpg", delete=False)
    im.save(tmp, format="JPEG", quality=90)
    return tmp.name


def _draw_text(slide, el: Element, fonts: dict):
    """绘制文本框：位置尺寸 + 字体样式 + 对齐。"""
    box = slide.shapes.add_textbox(_sx(el.x), _sy(el.y), _sx(el.w), _sy(el.h))
    tf = box.text_frame
    tf.word_wrap = True  # 超宽自动换行（不撑破文本框）
    st = el.style
    p = tf.paragraphs[0]
    p.alignment = _ALIGN[st.align if st else "left"]
    run = p.add_run()
    run.text = el.text or ""
    f = run.font
    f.size = Pt(st.font_size if st else 18)
    f.bold = st.bold if st else False
    f.color.rgb = _rgb(st.color if st else "#333333")
    f.name = fonts.get("body", "微软雅黑")  # 中文字体名在 pptx 中直接生效


def _draw_shape(slide, el: Element):
    """绘制装饰形状：矩形色块或细线（线用极扁矩形实现）。"""
    if el.shape == "line":
        h = max(el.h, 2)  # 线至少 2 虚拟像素高，保证可见
        shp = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, _sx(el.x), _sy(el.y), _sx(el.w), _sy(h))
    else:
        shp = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, _sx(el.x), _sy(el.y), _sx(el.w), _sy(el.h))
    shp.fill.solid()
    shp.fill.fore_color.rgb = _rgb(el.fill or "#000000")
    shp.line.fill.background()  # 去掉默认边框线
    shp.shadow.inherit = False  # 去掉默认阴影


def _draw_image(slide, el: Element, resolve_image: Callable[[int], str]):
    """绘制图片：解析路径 -> 居中裁剪到图框比例 -> 插入 -> 删除临时文件。"""
    src = resolve_image(el.image_upload_id)
    cropped = _fit_crop(src, el.w, el.h)
    slide.shapes.add_picture(cropped, _sx(el.x), _sy(el.y), _sx(el.w), _sy(el.h))
    Path(cropped).unlink(missing_ok=True)  # 临时裁剪文件用完即删


def render_deck(deck: DeckJSON, out_path: str, resolve_image: Callable[[int], str]):
    """渲染入口。

    Args:
        deck:          已通过 Pydantic 校验的 DeckJSON
        out_path:      输出 .pptx 路径（会覆盖旧文件）
        resolve_image: upload_id -> 本地图片文件路径 的解析函数
                       （调用方负责查库，渲染器不依赖数据库）
    """
    template = get_template(deck.template_id)
    fonts = template.fonts if template else {}

    prs = Presentation()
    prs.slide_width = Inches(SLIDE_W_IN)
    prs.slide_height = Inches(SLIDE_H_IN)
    blank = prs.slide_layouts[6]  # 空白版式（不用默认占位符）

    for page in deck.pages:
        slide = prs.slides.add_slide(blank)
        # 分层绘制：shape 底层 → image 中层 → text 顶层
        for el in page.elements:
            if el.type == "shape":
                _draw_shape(slide, el)
        for el in page.elements:
            if el.type == "image":
                _draw_image(slide, el, resolve_image)
        for el in page.elements:
            if el.type == "text":
                _draw_text(slide, el, fonts)

    prs.save(out_path)
