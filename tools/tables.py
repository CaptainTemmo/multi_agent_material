"""Conservative screening of JATS tables for reported mechanical properties."""

import re
from xml.etree.ElementTree import Element


_PROPERTY = re.compile(
    r"\b(?:(?:micro[- ]?|nano[- ]?|vickers |knoop |rockwell )?hardness|"
    r"(?:(?:ultimate |offset )?(?:tensile|yield|compressive|compression|bending|"
    r"flexural|shear|fracture|failure|bond|plateau|proof) (?:strengths?|stress(?:es)?))|"
    r"(?:young['’]?s?|elastic|elasticity|shear|compressive|flexural|indentation|"
    r"bulk|tensile) modul(?:us|i)|modulus of elasticity|"
    r"(?:fracture |impact )?toughness|(?:charpy |impact )energ(?:y|ies)|"
    r"elongations?|ductility|strain (?:at|to) (?:break|failure)|"
    r"reduction (?:in|of) area|fatigue (?:li(?:fe|ves|mit)|strength|resistance)|"
    r"endurance limit|(?:HCF|LCF) cycles?|cycles? to (?:failure|fracture)|"
    r"(?:mechanical|tensile|compressive|fatigue) properties)\b",
    re.I,
)
# Keep unit-sensitive symbols separate. E can be the volumetric energy density,
# Rp can be a roughness parameter and H can be the hatch distance.
_SYMBOL = re.compile(
    r"\b(?:UTS|YS|UCS|YTS|HV(?:\s*\d+(?:[.,]\d+)?)?|HRC|HBW|"
    r"R[pP]\s*0[.,]2|K[_ ]?[I1]C)\b|[Δ∆]K[_ ]?thr?\b|"
    r"(?<!\w)(?:R[mMeE]|σ[_ ]?(?:[bByYuUsS]|0[.,]2)|TS|E|H)\s*"
    r"[(\[/, ]*\s*(?:[MG]Pa|N/mm[²2])\b[)\]]?|"
    r"\b(?:El|EL|T\.E\.?|A\d*(?:mm)?)\s*[(\[/, ]*\s*%[)\]]?|"
    r"\bN[_ ]?[fF]\s*[(\[/, ]*\s*[Cc]ycles?\b[)\]]?"
)
_CONTEXT = re.compile(
    r"\b(?:fatigue|compressi(?:on|ve)|tensile|mechanical (?:test|behaviou?r)|"
    r"stiffness|strengths?|modul(?:us|i)|fracture|MPa|GPa|S[-–]N)\b", re.I
)
_SETUP = re.compile(
    r"\b(?:dimension(?:s|al)?|geometr(?:y|ies)|settings?|specimen size|"
    r"test(?:ing)? (?:conditions?|parameters?|set[- ]?up)|"
    r"(?:process|processing|printing|manufacturing) parameters?|"
    r"test matrix|load(?:ing)? (?:conditions?|parameters?))\b", re.I
)


def _tag(element: Element) -> str:
    return element.tag.rsplit("}", 1)[-1]


def _text(element: Element) -> str:
    return " ".join("".join(element.itertext()).split())


def _labels(wrap: Element):
    # Also inspect the left edge of transposed tables and the first two rows
    # of tables without explicit th/thead (including CALS row/entry).
    row_number = 0
    for row in wrap.iter():
        if _tag(row) not in {"tr", "row"}:
            continue
        row_number += 1
        for i, cell in enumerate(row):
            if _tag(cell) == "th" or i == 0 or row_number <= 2:
                yield _text(cell)


def classify(root: Element) -> tuple[str, str]:
    """筛查 JATS 主文及浮动表格中的力学性能，含对照和综述，排除仅工艺参数。

    优先看表头及转置行名，再看题注，匹配性能术语或带约束的缩写。
    需至少一个数值单元格，限制单个表头长度以过滤纯说明的元数据表。
    仅有测试条件、单位、图像表或缺正文时保留「未知」供复核。
    「否」指 XML 范围内未检出，不涵盖外部补充文件和图中的数据。
    「是」仅说明表格涉及性能，不保证是本文测量或目标材料的数值。
    """
    wraps = [e for e in root.iter() if _tag(e) == "table-wrap"]
    uncertain = caption_match = None
    for index, wrap in enumerate(wraps, 1):
        info = {_tag(e): _text(e) for e in wrap if _tag(e) in {"label", "caption"}}
        label = info.get("label") or wrap.get("id") or f"第 {index} 张表"
        caption = info.get("caption", "")
        labels = list(_labels(wrap))
        if not labels:
            uncertain = uncertain or f"{label} 无可读表格行，需复核"
            continue
        # A dataset description or feature dictionary may mention properties
        # but contain no measurements. Require a numeric data cell.
        numeric = any(
            _tag(c) in {"td", "entry"} and re.match(r"^[<>≈~≤≥±−+-]?\s*\d", _text(c))
            for c in wrap.iter()
        )
        for field in labels:
            hit = _PROPERTY.search(field) or _SYMBOL.search(field)
            if hit and numeric and len(field) < 100:
                return "是", f"{label} 表头或行名含 {hit[0]}"
            if hit:
                uncertain = uncertain or f"{label} 涉及 {hit[0]}，未确认性能数值"
        hit = _PROPERTY.search(caption) or _SYMBOL.search(caption)
        if hit and numeric and not _SETUP.search(caption):
            caption_match = caption_match or f"{label} 题注含 {hit[0]}"
        hint = hit or _CONTEXT.search(" | ".join([caption, *labels]))
        if hint and not uncertain:
            uncertain = f"{label} 涉及 {hint[0]}，未确认性能列"
    if caption_match:
        return "是", caption_match
    if uncertain:
        return "未知", uncertain
    if not any(_tag(e) == "body" for e in root.iter()):
        return "未知", "XML 缺正文，无法排除力学性能表"
    if not wraps:
        return "否", "正文及浮动区未检出 JATS 表格"
    return "否", f"{len(wraps)} 张表的题注、表头和行名未检出力学性能"
