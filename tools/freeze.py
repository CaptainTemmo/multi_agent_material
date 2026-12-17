"""Build a text-minimal corpus from the selected OA JATS files, or check a re-download."""
import argparse
import csv
import hashlib
import json
import re
from collections import Counter
from xml.etree import ElementTree as ET

from matkg import db
from matkg.abstract import describe, spans
from tools.collect import CACHE, S3
from tools.tables import classify
from tools.composition import read as read_composition

DATA = db.DATA
PARTS = ("part_a.json", "part_b.json", "part_c.json")


def text(e):
    return "" if e is None else " ".join("".join(e.itertext()).split())


def parse(path, deep):
    root = ET.parse(path).getroot()
    pid = path.stem
    meta = root.find("./front/article-meta")
    if meta is None:
        return
    doi = meta.findtext("article-id[@pub-id-type='doi']")
    year = meta.findtext("pub-date[@pub-type='epub']/year") or meta.findtext("pub-date/year")
    title = text(meta.find("./title-group/article-title"))
    abstract = text(meta.find("abstract"))
    if not doi or not title or not year or len(abstract) < 150:
        return
    cues = spans(abstract)
    tags = describe(cues)
    if tags["material"] == "未检出" or "LPBF" not in tags["process"]:
        return
    if pid not in deep and re.search(r"retract|correction|erratum", title, re.I):
        return
    kind = {"research-article": "研究论文", "review-article": "综述",
            "data-paper": "数据论文", "brief-report": "简报"}.get(root.get("article-type"), "期刊论文")
    if re.search(r"\breview\b", title, re.I):
        kind = "综述"
    if re.search(r"^dataset\b|^data (?:on|obtained)", title, re.I):
        kind = "数据论文"
    table, basis = classify(root)
    if pid in TABLE_REVIEW:
        table, basis = TABLE_REVIEW[pid]
    ambiguous = re.search(r"Ti-?6Al-?7Nb|EBM\b|AlSi10Mg|electron beam|316L", title + " " + abstract, re.I)
    diff = "高" if ambiguous or kind == "综述" or table == "未知" else (
        "低" if table == "是" and any(s in tags["property"] for s in ("抗拉强度", "硬度", "屈服强度")) else "中")
    return dict(id=pid, doi=doi.lower().strip(), title=title, year=int(year), type=kind,
                url=f"https://pmc.ncbi.nlm.nih.gov/articles/{pid}/", xml=S3.format(pmc=pid),
                material="Ti-6Al-4V", composition=read_composition(root, pid) if pid in deep else None,
                table=table, table_basis=basis, difficulty=diff,
                abstract_sha256=hashlib.sha256(abstract.encode()).hexdigest(), cues=cues)


TABLE_REVIEW = {
    "PMC11433536": ("否", "表 7 为疲劳模型拟合误差，排除"),
    "PMC13764762": ("否", "表 1–3 为研究方法、粉末和工艺参数"),
    "PMC5506958": ("否", "表 2 为衍射弹性常数，排除"),
    "PMC8481248": ("是", "表 2 含 0.2% 偏移应力与应变"),
    "PMC9965575": ("否", "表 1 为残余应力，未设强度等性能列"),
}


def candidates(deep):
    pool = {}
    for path in sorted(CACHE.glob("PMC*.xml")):
        paper = parse(path, deep)
        if paper:
            pool[paper["id"]] = paper
    return pool


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--create", action="store_true", help="refresh tracked outputs after review")
    parser.add_argument("--list", action="store_true", help="screen available XML files")
    args = parser.parse_args()
    parts = {name: db.load(DATA / name) for name in PARTS}
    deep = {r["pmc"] for rows in parts.values() for r in rows}
    if args.list:
        for pid, p in candidates(deep).items():
            print(pid, p["table"], p["title"])
        return
    from tools.verify_sources import verify
    ids = (DATA / "selection.txt").read_text(encoding="utf-8").split()
    selected = [parse(CACHE / (pid + ".xml"), deep) for pid in ids]
    if len(set(ids)) != 100 or len(ids) != 100 or not deep.issubset(ids) or not all(selected):
        raise ValueError("筛选清单不完整")
    if len(set(p["doi"] for p in selected)) != len(selected):
        raise ValueError("DOI 重复")
    anchors = {"/".join(key): row for key, row in verify().items()}
    inputs = {**parts, "anchors.json": anchors, "papers.json": selected}
    digest = db.sha(inputs)
    if not args.create:
        if digest != db.load(DATA / "manifest.json")["sha256"]:
            raise ValueError("源数据或抽取规则已变化，请逐项核对差异")
        for file, obj in inputs.items():
            if obj != db.load(DATA / file):
                raise ValueError(file + " 与回源结果不一致")
        print("全部回源结果一致", digest)
        return
    for name, obj in [("papers.json", selected), ("anchors.json", anchors),
                      ("manifest.json", {"sha256": digest, "schema": 1})]:
        (DATA / name).write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with (DATA / "catalog.csv").open("w", encoding="utf-8-sig", newline="") as f:
        out = csv.writer(f)
        out.writerow("PMCID DOI 公开链接 标题 年份 类型 材料体系 含力学性能表 判定依据 抽取难度 层级 摘要工艺 摘要组织 摘要性能 摘要方法 摘要量纲线索".split())
        for p in selected:
            d = describe(p["cues"])
            out.writerow([p[k] for k in "id doi url title year type material table table_basis difficulty".split()]
                         + ["深度" if p["id"] in deep else "摘要", d["process"], d["structure"], d["property"], d["method"], d["signal"]])
    print("冻结完成", digest, Counter(p["table"] for p in selected))


if __name__ == "__main__":
    main()
