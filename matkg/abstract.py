"""First mention per concept in an abstract. Mentions are not experimental claims."""
import re

RULES = {
    "material": {
        "Ti-6Al-4V": r"Ti[\s–−-]*6[\s–−-]*Al[\s–−-]*4[\s–−-]*V|Ti64\b|TC4\b"
    },
    "process": {
        "LPBF": r"\b(?:l[- ]?pbf|slm|dmls|pbf[- ]?lb(?:/m)?)\b|selective(?:ly)?[ -]laser[ -]melt\w*|laser(?:[ -]based)?[ -]powder[ -]bed[ -]fusion|powder bed fusion.{0,8}laser",
        "热处理": r"heat[ -]treat\w*|thermally treated",
        "热等静压": r"\bHIP\b|hot isostatic press\w*",
        "退火": r"anneal\w*",
        "去应力": r"stress[- ]relie\w*",
        "预热": r"pre[- ]?heat\w*",
        "激光功率": r"laser power",
        "扫描参数": r"scan(?:ning)? (?:speed|strategy|strategies|velocity)",
        "能量密度": r"energy densit\w*",
        "表面处理": r"polish\w*|surface treat\w*|peening",
    },
    "method": {
        "数值模拟": r"simulation\w*|finite element\w*|numerical (?:model\w*|stud\w*)",
        "机器学习": r"machine learning|neural network\w*|XGBoost",
        "X射线衍射": r"\bXRD\b|X-ray diffraction",
        "电子背散射衍射": r"\bEBSD\b|electron backscatter diffraction",
        "扫描电镜": r"\bSEM\b|scanning electron microscop\w*",
        "断层成像": r"tomograph\w*|micro-CT",
        "拉伸试验": r"tensile test\w*",
        "压缩试验": r"compression test\w*",
        "疲劳试验": r"fatigue test\w*",
    },
    "signal": {
        "温度": r"\d+(?:\.\d+)?\s*°\s*C\b",
        "应力单位": r"\d+(?:\.\d+)?\s*MPa\b",
        "硬度单位": r"\d+(?:\.\d+)?\s*HV\b",
        "功率": r"\d+(?:\.\d+)?\s*W\b",
        "速度": r"\d+(?:\.\d+)?\s*mm/s\b",
    },
    "structure": {
        "马氏体": r"martensit\w*|α[′’']",
        "α+β": r"α\s*[\+/]\s*β",
        "片层": r"lamell\w*",
        "柱状晶": r"columnar \w*",
        "等轴晶": r"equiaxed",
        "孔隙": r"porosity|pores?\b|porous",
        "晶粒": r"\bgrains?\b",
        "织构": r"texture\w*",
        "缺陷": r"defects?|lack[- ]of[- ]fusion",
        "熔池": r"melt[ -]?pool\w*|molten pool\w*",
        "界面": r"interfac\w*",
        "微观组织": r"microstructur\w*",
        "晶格结构": r"lattice\w*",
    },
    "property": {
        "抗拉强度": r"\bUTS\b|tensile strength",
        "屈服强度": r"\bYS\b|yield (?:strength|stress)",
        "延伸率": r"elongation",
        "硬度": r"(?:micro[ -]?)?hardness|\bHV\b",
        "疲劳": r"fatigue",
        "压缩": r"compressi(?:ve|on)",
        "塑性": r"ductil\w*|plasticity",
        "断裂": r"fracture",
        "弹性模量": r"modulus|stiffness",
        "残余应力": r"residual stress\w*",
        "润湿性": r"wetting|wettability",
        "温度场": r"temperature (?:field|distribution)\w*",
        "耐蚀性": r"corrosion",
        "磨损": r"wear\b",
        "相对密度": r"relative density|densification",
        "表面粗糙度": r"roughness",
        "力学性能": r"mechanical (?:propert\w*|performance|behavio\w*)",
        "拉伸": r"tensile",
        "强度": r"strength\w*",
    }
}


def spans(abstract):
    """Keep offsets and isolated terms, never the abstract. Unicode offsets, half-open."""
    out = []
    for topic, rules in RULES.items():
        for concept, pattern in rules.items():
            match = re.search(pattern, abstract, re.I)
            if match:
                out.append(dict(topic=topic, term=match[0], start=match.start(), end=match.end()))
    return sorted(out, key=lambda item: item["start"])


def describe(cues):
    tags = {topic: [] for topic in RULES}
    for item in cues:
        if item["end"] - item["start"] != len(item["term"]) or item["start"] < 0:
            raise ValueError("摘要定位不合法")
        for label, pattern in RULES[item["topic"]].items():
            if re.fullmatch(pattern, item["term"], re.I) and label not in tags[item["topic"]]:
                tags[item["topic"]].append(label)
    return {k: "、".join(v) or "未检出" for k, v in tags.items()}
