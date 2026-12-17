"""Read only the selected alloy row, not the ASTM limits or Ti-6Al-7Nb controls."""
import re

# table index, header tr index, data tr index (all one-based), context
TABLES = {
    "PMC8911846": (1, 1, 2, "粉末化学分析，质量百分比"),
    "PMC8875346": (1, 1, 2, "粉末比例，表头仅标 %"),
    "PMC10648098": (1, 1, 3, "粉末实测，质量百分比"),
    "PMC11433528": (1, 1, 2, "粉末报告值，质量百分比"),
    "PMC6356939": (2, 1, 2, "粉末报告值，质量百分比"),
    "PMC12787245": (1, 1, 2, "粉末供应商证书，质量百分比"),
    "PMC13363186": (1, 2, 3, "粉末报告值，质量百分比"),
}
PARAGRAPHS = {"PMC8509325": (5, "Ti-6Al-4V ELI"), "PMC5951421": (9, "Ti6Al4V"),
              "PMC12347111": (4, "Ti6Al4V")}


def read(root, pid):
    if pid in PARAGRAPHS:
        n, label = PARAGRAPHS[pid]
        if label not in "".join(root.findall(".//body//p")[n-1].itertext()):
            raise ValueError(pid + " 牌号来源有变")
        return dict(grade=label, Al=None, V=None, basis="仅确认牌号，未采集元素比例", location=f"正文 p{n}")
    table, h, row, basis = TABLES[pid]
    t = root.findall(".//table-wrap")[table - 1]
    cells = [["".join(c.itertext()).strip() for c in tr] for tr in t.findall(".//tr")]
    if "7Nb" in cells[row-1][0] or "ASTM" in cells[row-1][0]:
        raise ValueError(pid + " 非目标成分行")
    elements = {m: cells[row-1][cells[h-1].index(m)] for m in ("Al", "V")}
    if not all(re.fullmatch(r"\d+(?:\.\d+)?", x) for x in elements.values()):
        raise ValueError(pid + " 原始比例需复核")
    return dict(grade="Ti-6Al-4V", **elements, basis=basis,
                location=f'{t.get("id")} · 含表头第 {row} 行 · Al、V 列')
