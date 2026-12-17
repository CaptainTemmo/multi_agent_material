"""A bounded Chinese query planner and a common deterministic answer renderer."""
import operator
import re
from collections import defaultdict
from dataclasses import dataclass

from . import db

ALIASES = {
    "UTS": r"抗拉强度|极限拉伸强度|UTS",
    "YS": r"屈服强度|(?<![A-Za-z])YS\b",
    "EL": r"延伸率|伸长率|(?<![A-Za-z])EL\b",
    "Hardness": r"硬度|Hardness|\bHV\b",
    "UCS": r"抗压强度|压缩强度|UCS",
}
OPS = {">=": operator.ge, "<=": operator.le, ">": operator.gt, "<": operator.lt, "=": operator.eq}
WORDS = {"≥": ">=", "≤": "<=", "不低于": ">=", "至少": ">=", "不小于": ">=",
         "不超过": "<=", "至多": "<=", "高于": ">", "大于": ">", "低于": "<", "小于": "<"}
# AND across dimensions, OR within a dimension.
GROUPS = [
    ("process", {"原始态": "原始态", "多步": "多步", "热等静压": "HIP", "HIP": "HIP",
                 "退火": "退火", "去应力": "去应力"}),
    ("process", {"炉冷": "炉冷", "水淬": "水淬", "缓冷": "缓冷"}),
    ("structure", {"马氏体": "马氏体", "三态": "三态", "片层": "片层", "网状": "网状",
                   "柱状": "柱状", "针状": "针状", "等轴": "等轴"}),
    ("condition", {"水平": "水平", "竖直": "竖直"}),
    ("condition", {"室温": "室温"}),
]
MEASUREMENT = r"(?:为|值)?\s*(?:([><]=?|=)\s*(\d+(?:\.\d+)?)\s*([a-zA-Z]+|%)?)?"
TEMPERATURE = r"(?<!\d)(\d{3,4})\s*(?:°\s*C|度)"
ELEMENT = r"(?<![a-z0-9])(Al|V)\s*(?:含量)?\s*([<>]=?|=)\s*(\d+(?:\.\d+)?)\s*%"
UNSUPPORTED = r"疲劳|寿命|腐蚀|弯曲|模量|韧性|断裂强度|CTE|蠕变|[<>]=?\s*-\d"
EXAMPLES = [
    "多步热处理后，哪些三态组织试样的 UTS ≥ 1080 MPa 且延伸率 ≥ 15%？",
    "PMC8911846 中 850 °C 炉冷和水淬的抗拉强度分别是多少？",
    "含马氏体的原始态试样中，哪一个屈服强度最高？",
    "PMC8509325 的抗压强度如何变化？",
    "粉末 Al ≥ 6.5% 且含三态组织的水平试样，室温抗拉强度是多少？",
    "PMC6356939 去应力后的硬度是多少？",
    "哪些原始态抗拉强度存在跨文献差异？",
    "哪些文献摘要同时提到疲劳和热处理？",
    "PMC8875346 950 °C 退火的屈服强度是多少？",
]
EMPTY = "当前证据不足，无法回答。未命中不代表文献没有报道。"


@dataclass
class Plan:
    papers: list
    samples: list
    metrics: list
    filters: list
    groups: list
    temperatures: list
    rank: str
    conflict: bool
    unsupported: bool
    elements: tuple = ()


def normalize(q):
    standard = q.replace("℃", "°C").replace("％", "%")
    for old, new in WORDS.items():
        standard = standard.replace(old, new)
    return standard


def plan(q, names):
    standard = normalize(q)
    papers = re.findall(r"PMC\d+", standard.upper())
    samples = [s for s in names if not s.isnumeric() and s not in ("SLM", "HIP", "1000 °C") and
               re.search(r"(?<![A-Za-z0-9-])" + re.escape(s) + r"(?![A-Za-z0-9-])", q, re.I)]
    metrics, filters = [], []
    for metric, regex in ALIASES.items():
        for m in re.finditer("(?:" + regex + ")" + MEASUREMENT, standard, re.I):
            if metric not in metrics:
                metrics.append(metric)
            if m[1]:
                unit = (m[3] or "").upper()
                valid = {"EL": "%", "Hardness": "HV"}.get(metric, "MPA")
                if unit and unit != valid:
                    return Plan([], [], [], [], [], [], "", False, True)
                filters.append((metric, m[1], float(m[2])))
    groups = []
    for where, words in GROUPS:
        hits = [v for k, v in words.items() if k in standard]
        if hits:
            groups.append((where, hits))
    temps = re.findall(TEMPERATURE, standard, re.I)
    rank = "max" if "最高" in q or "最大" in q else "min" if "最低" in q or "最小" in q else ""
    conflict = bool(re.search("冲突|跨文献差异", q))
    elements = tuple((sym.capitalize(), op, float(amount)) for sym, op, amount in
                     re.findall(ELEMENT, standard, re.I))
    unsupported = (not metrics and not conflict or
                   bool(re.search(UNSUPPORTED, standard, re.I)) or
                   len(re.findall(r"[<>]=?|(?<![<>])=", standard)) != len(filters) + len(elements))
    return Plan(papers, samples, metrics, filters, groups, temps, rank, conflict, unsupported, elements)


def paper_search(q, documents, *, terms=None):
    fields = ("process", "structure", "property", "method", "signal")
    if terms is None:
        terms = {tag for d in documents for k in fields for tag in d.get(k, "未检出").split("、")
                 if tag in q and tag != "未检出"}
    terms = sorted(terms)
    ids = re.findall(r"PMC\d+", q.upper())
    hits = [p["id"] for p in documents if (terms or ids) and (not ids or p["id"] in ids)
            and all(any(t in p.get(k, "未检出").split("、") for k in fields) for t in terms)]
    return {"answer": f"摘要命中 {len(hits)} 篇，仅表示概念共现。" if hits else EMPTY,
            "steps": ["摘要概念索引", "交集筛选 " + "、".join(terms)], "papers": hits, "facts": []}


def select(spec, candidates):
    """One group = one article, one specimen state. Never join two papers on a sample label."""
    buckets = defaultdict(dict)
    for row in candidates:
        if spec.elements:
            comp = row.get("composition") or {}
            if not all(comp.get(m) is not None and OPS[op](float(comp[m]), cutoff)
                       for m, op, cutoff in spec.elements):
                continue
        if spec.papers and row["paper"] not in spec.papers:
            continue
        if spec.samples and row["sample"] not in spec.samples:
            continue
        if not all(any(w in row[k] for w in words) for k, words in spec.groups):
            continue
        if spec.temperatures and not any(
                re.search(r"(?<!\d)" + temp + r"(?:\s*°C|、)", row["process"]) for temp in spec.temperatures):
            continue
        buckets[row["sid"]][row["metric"]] = row
    hits = []
    for group in buckets.values():
        if not all(m in group for m in spec.metrics):
            continue
        if all(OPS[op](group[m]["value"], val) for m, op, val in spec.filters):
            hits.append(group)
    if hits and spec.rank and spec.metrics:
        key = spec.metrics[0]
        target = (max if spec.rank == "max" else min)(g[key]["value"] for g in hits)
        hits = [g for g in hits if g[key]["value"] == target]
    return [g[m] for g in hits for m in (spec.metrics or sorted(g))]


def render(rows, steps, note=""):
    rows = sorted(rows, key=lambda r: (r["sid"], r["metric"]))
    result = defaultdict(list)
    for r in rows:
        result[r["sid"]].append(f'{r["metric"]} {r["raw"]} {r["unit"]}')
    lines = [f'{sid} · {"，".join(values)}' for sid, values in result.items()]
    if len(lines) > 4:
        lines = [f"命中 {len(lines)} 个试样状态。"] + lines[:3] + ["其余见证据列表"]
    answer = "；".join(lines) + "。" if rows else EMPTY
    if rows and note:
        answer += note
    elif len({r["paper"] for r in rows}) > 1:
        answer += "跨论文仅比较报告值，取向和测试条件可能不同。"
    return {"answer": answer, "steps": steps, "facts": rows,
            "papers": sorted({r["paper"] for r in rows})}


class QueryAgent:
    def __init__(self, conn, version):
        self.conn, self.version = conn, version
        self.names = [r[0] for r in conn.execute(
            "SELECT DISTINCT sample FROM samples WHERE version=?", (version,))]
        # A quarantined name is still a constraint. Its measurements are never candidates.
        for (detail,) in conn.execute(
                "SELECT detail FROM events WHERE version=? AND status='quarantined'", (version,)):
            name = detail.split(" · ", 1)[0].partition("/")[2]
            if name and name not in self.names:
                self.names.append(name)

    def ask(self, q):
        if "摘要" in q:
            return paper_search(q, db.papers(self.conn, self.version))
        return self.execute(plan(q, self.names))

    def execute(self, spec):
        if spec.unsupported:
            return render([], ["未识别指标、单位或超出支持范围"])
        steps = [f"快照 v{self.version} · Ti-6Al-4V", "关联文献、试样及工艺",
                 "匹配组织与测试条件", "同一试样关联 " + "、".join(spec.metrics)]
        rows = db.facts(self.conn, self.version)
        if spec.conflict:
            pairs = db.records(self.conn, "SELECT * FROM conflicts WHERE version=?", (self.version,))
            selected = {r["id"] for r in select(spec, rows)}
            pairs = [p for p in pairs if p["a"] in selected or p["b"] in selected]
            keep = {p[k] for p in pairs for k in ("a", "b")}
            return render([r for r in rows if r["id"] in keep], steps + ["展开差异关系两端"],
                          "。".join(p["reason"] for p in pairs))
        if spec.filters:
            steps.append("且满足 " + "，".join(f"{m} {op} {val:g}" for m, op, val in spec.filters))
        if spec.rank:
            steps.append("在匹配组内按中心值取极值")
        return render(select(spec, rows), steps + ["回读表格或正文依据"])
