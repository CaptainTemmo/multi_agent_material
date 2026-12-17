"""离线从 10 篇 PMC JATS 重取性能值，并核对入选的短引文。

运行 python tools/verify_sources.py，输入为仓库外本地目录中的 .work/PMC*.xml 和 data/part_*.json。
这是针对选定表格和句式的定位器，不是通用全文抽取器。选择器不包含性能值。
所有坐标从 1 开始。pN 为 body//p 的文档序号，表行含 tbody 中的材料分组行。
"""

import json
from pathlib import Path
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parents[1]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))
from matkg.db import LOCAL

# 表 ID、试样所在列（0 表示由热处理组合识别）、性能列。
TABLES = {
    "PMC8911846": ("materials-15-01978-t003", 0, [8, 9, 10]),
    "PMC8875346": ("micromachines-13-00331-t004", 2, [3, 4]),
    "PMC10648098": ("materials-16-06947-t002", 1, [2, 3, 4]),
    "PMC11433528": ("materials-17-04604-t006", 1, [3, 4, 5]),
    "PMC6356939": ("materials-12-00321-t004", 1, [3, 4, 7]),
    "PMC12787245": ("materials-19-00080-t009", 1, [3, 5]),
    "PMC5951421": ("materials-11-00537-t002", 1, [2, 3, 4]),
}

# 每组第一项为性能来源（有表取 tbody 行，无表取正文 p），其余为各条引文来源。
# 整数表示正文 p；(表号, 行号) 表示同一篇文献的另一个表格行。
ANCHORS = {
    "PMC8911846": {
        "As-printed": (1, (1, 1), 33),
        "HT850FC": (2, (1, 1), 19),
        "HT850WC": (3, (1, 1), 20),
        "HT1020FC": (5, (1, 1), 24),
    },
    "PMC8875346": {
        "SLM-printed": (1, 6, 27),
        "850": (3, 6, 19),
        "950": (4, 6, 20),
        "1050": (5, 6, 20),
    },
    "PMC10648098": {
        "AF-H": (1, 5, 11), "AF-V": (2, 5, 11),
        "HLT-H": (7, 5, 17), "HLT-V": (8, 5, 17),
    },
    "PMC8509325": {
        "As-built": (28, 5, 28), "1000 °C": (28, 5, 7, 17),
    },
    "PMC11433528": {
        "S5": (7, (1, 1), 23), "S8": (10, (1, 1), 39),
    },
    "PMC6356939": {
        "As-built": (1, 24, (3, 1)), "Stress relieving": (2, 9, (3, 2)),
    },
    "PMC12787245": {
        "S0-as-build": (2, 21, 36),
        "S2-900": (4, (3, 2), 28),
        "S4-1000": (6, (3, 4), 29),
    },
    "PMC5951421": {"SLM": (1, 12, 17)},
    "PMC12347111": {"AT": (13, 4, 13), "HIP": (14, 4, 14)},
    "PMC13363186": {"As-built": (44, 16, 44)},
}

# 全名连同单位匹配，不能将 ΔRm、断裂应力或别的单位当成 UTS。
UTS, YS, EL, HV, UCS = "UTS (MPa)", "YS (MPa)", "EL (%)", "Hardness (HV)", "UCS (MPa)"
ALIASES = {
    UTS: ["UTS/MPa", "Ultimate Tensile Strength (MPa)", "Rm [MPa]", "tensile strength (MPa)"],
    YS: ["YS/MPa", "Yield Strength (MPa)", "yield strength (MPa)", "Rp0.2 [MPa]"],
    EL: ["T.E%", "El (%)", "A25mm [%]", "A [%]", "Elongation (%)", "elongation (%)", "ductility (%)"],
    HV: ["hardness (HV)"],
    UCS: ["compressive strength (MPa)"],
}
CANONICAL = {name: metric for metric, names in ALIASES.items() for name in [metric, *names]}


def text(element):
    return " ".join("".join(element.itertext()).split())


def normalized(value):
    return " ".join(unicodedata.normalize("NFKC", value).split())


def check_quotes(root, quotes, anchors):
    for item, ref in zip(quotes, anchors, strict=True):
        if isinstance(ref, int):
            block = text(root.findall("body//p")[ref - 1])
        else:
            number, index = ref
            (table,) = [w for w in root.iter("table-wrap") if w.findtext("label") == f"Table {number}"]
            row = table.findall(".//tbody/tr")[index - 1]
            block = " | ".join(text(cell) for cell in row)
        quote = normalized(item["quote"])
        if not quote or quote not in normalized(block):
            raise ValueError(f"引文未命中指定位置 {ref}: {quote}")


def table_row(root, pmc, sample, index):
    table_id, key_col, columns = TABLES[pmc]
    (table,) = root.findall(f".//table-wrap[@id='{table_id}']")
    # 首层表头足以覆盖所选指标。按 colspan 展开，避免二级表头 Aging 让列错位。
    heads = [
        text(cell) for cell in table.find(".//thead/tr")
        for _ in range(int(cell.get("colspan", "1")))
    ]
    body = table.findall(".//tbody/tr")
    row = body[index - 1]
    cells = [text(cell) for cell in row]
    if len(cells) != len(heads) or any(
        c.get("colspan", "1") != "1" or c.get("rowspan", "1") != "1" for c in row
    ):
        raise ValueError(f"{table_id} 第 {index} 行排版不匹配")
    if pmc in {"PMC11433528", "PMC12787245"}:
        group = next(text(r[0]) for r in reversed(body[:index]) if len(r) == 1)
        if group != "Ti-6Al-4V":
            raise ValueError(f"材料组不匹配: {group}")
    if key_col:
        label = cells[key_col - 1]
    else:
        # 表 3 中 850 °C 水淬有两行。排除带二次时效的行，并校验保温时间。
        num, temp, hours, cooling, *aging = cells[:7]
        if num != str(index) or any(a not in ("", "-") for a in aging):
            raise ValueError("试样编号或时效条件不符")
        if hours != {"": "", "850": "2", "1020": "1"}[temp]:
            raise ValueError("保温时间不符")
        label = f"HT{temp}{cooling}" if temp or cooling else "As-printed"
    if label != sample:
        raise ValueError(f"试样不符: {label!r} != {sample!r}")
    return {
        "location": f"{table_id} · tbody/tr[{index}] · 列 {','.join(map(str, columns))} · {label}",
        "headers": [heads[c - 1] for c in columns],
        "cells": [cells[c - 1] for c in columns],
    }


def prose_row(root, pmc, sample, index):
    paragraph = root.findall("body//p")[index - 1]
    sec = next(s for s in root.iter("sec") if paragraph in s)
    sentences = re.split(r"(?<=[.!?])\s+", text(paragraph))
    if pmc == "PMC8509325":
        if "Compressive Test" not in sec.findtext("title"):
            raise ValueError("需在抗压试验章节读取强度")
        if sample == "As-built":
            anchor = "The as-built sample"
            patterns = [("compressive strength", "MPa", r"compressive strength \(")]
        else:
            anchor = "Lastly, at 1000 °C,"
            patterns = [("compressive strength", "MPa", r"strength value was lowest \(")]
    elif pmc == "PMC12347111":
        anchor = f"In the {sample} state,"
        patterns = [(name, unit, name + " of ") for name, unit in (
            ("tensile strength", "MPa"), ("yield strength", "MPa"), ("elongation", "%")
        )]
    else:
        anchor = "The comparative analysis reveals that the as-built condition"
        # 前一段明确说明 Figure 11b 的两个量是 UTS 和断后伸长率。
        if "elongation at fracture" not in text(root.findall("body//p")[index - 2]):
            raise ValueError("缺少对 ductility 量纲和含义的交叉核对")
        patterns = [
            ("hardness", "HV", r"hardness \("),
            ("UTS", "MPa", r"UTS \("),
            ("ductility", "%", "ductility of "),
        ]
    ((number, sentence),) = [
        (i, s) for i, s in enumerate(sentences, 1) if s.startswith(anchor)
    ]
    headers, cells = [], []
    for name, unit, prefix in patterns:
        regex = prefix + r"(approximately |about |≈)?(\d+(?:\.\d+)?(?: ± \d+(?:\.\d+)?)?)\s*"
        ((approx, value),) = re.findall(regex + re.escape(unit) + r"(?!\w)", sentence)
        headers.append(f"{name} ({unit})")
        cells.append(("≈" if approx else "") + value)
    return {
        "location": f"{sec.get('id')} · (body//p)[{index}] · 第 {number} 句 · {sample}",
        "headers": headers,
        "cells": cells,
    }


def verify():
    """返回独立重取的原始列和值。任何缺失、歧义或不一致均终止。"""
    results, roots = {}, {}
    for part in "abc":
        source = ROOT / "data" / f"part_{part}.json"
        for item in json.loads(source.read_text(encoding="utf-8")):
            pmc, sample = key = item["pmc"], item["sample"]
            try:
                if key in results:
                    raise ValueError("重复试样")
                index, *anchors = ANCHORS[pmc][sample]
                if pmc not in roots:
                    xml = LOCAL / ".work" / f"{pmc}.xml"
                    if not xml.is_file():
                        raise FileNotFoundError(f"缺少开放获取 JATS 缓存 {xml}")
                    roots[pmc] = ET.parse(xml).getroot()
                    if roots[pmc].findtext(".//article-id[@pub-id-type='pmcid']") != pmc:
                        raise ValueError("文献 ID 不符")
                root = roots[pmc]
                check_quotes(root, item["evidence"], anchors)
                extract = table_row if pmc in TABLES else prose_row
                row = extract(root, pmc, sample, index)
                if [CANONICAL[h] for h in row["headers"]] != item["row"]["headers"]:
                    raise ValueError(f"指标、顺序或单位不符: {row}")
                if row["cells"] != item["row"]["cells"]:
                    raise ValueError(f"性能值、误差或近似符号不符: {row}")
                results[key] = row
            except (ValueError, IndexError, KeyError, StopIteration, ET.ParseError) as exc:
                raise ValueError(f"{pmc}/{sample} 校核失败: {exc}") from exc
    expected = {(pmc, s) for pmc, groups in ANCHORS.items() for s in groups}
    if expected != results.keys():
        raise ValueError(f"缺少试样: {expected - results.keys()}")
    return results


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        rows = verify()
    except (FileNotFoundError, ValueError) as problem:
        sys.stderr.reconfigure(encoding="utf-8")
        sys.exit(str(problem))
    for (pmc, sample), row in rows.items():
        print(pmc, sample, row["location"])
    print(f"已核对 {len(ANCHORS)} 篇，{len(rows)} 组，{sum(len(r['cells']) for r in rows.values())} 个性能值。")
