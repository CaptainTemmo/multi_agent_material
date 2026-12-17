"""Optional online discovery. Never needed by the offline demo; XML is local cache only."""
import concurrent.futures
import json
import re
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))
from matkg.db import LOCAL

CACHE = LOCAL / ".work"
CACHE.mkdir(parents=True, exist_ok=True)
SEARCH = ('(Ti6Al4V OR "Ti-6Al-4V") AND (LPBF OR SLM OR "selective laser melting" '
          'OR "laser powder bed fusion" OR "selective laser melted" OR "L-PBF")')
S3 = "https://pmc-oa-opendata.s3.us-east-1.amazonaws.com/{pmc}.1/{pmc}.1.xml"


def get(url):
    for i in range(3):
        try:
            with urllib.request.urlopen(url, timeout=35) as res:
                return res.read()
        except OSError as exc:
            if i == 2 or getattr(exc, 'code', 0) in (404, 403):
                raise
            time.sleep(2 ** i)


def search(page):
    params = urllib.parse.urlencode({
        "filter": "title_and_abstract.search:" + SEARCH + ",has_pmcid:true,has_abstract:true",
        "per_page": 100, "page": page, "select": "doi,title,ids,publication_year"
    })
    result = json.loads(get("https://api.openalex.org/works?" + params))
    print(result["meta"]["count"], result["results"][:1], flush=True)
    records = {}
    for row in result["results"]:
        key = re.search(r"(\d+)/?$", str(row['ids'].get("pmcid", "")))
        if key and row["doi"]:
            records["PMC" + key[1]] = row["title"]
    (CACHE / f"hits{page}.json").write_text(json.dumps(records, ensure_ascii=False), encoding="utf-8")
    print("candidates", len(records), flush=True)
    return records


def fetch(pmc):
    assert re.fullmatch("PMC[0-9]+", pmc)
    path = CACHE / f"{pmc}.xml"
    if path.exists():
        return
    try:
        data = get(S3.format(pmc=pmc))
        root = ET.fromstring(data)
        check = root.find(".//article-id[@pub-id-type='pmcid']")
        if check is None:
            check = root.find(".//article-id[@pub-id-type='pmc']")
        if check is None or check.text.removeprefix("PMC") != pmc[3:]:
            raise ValueError("unexpected PMC ID")
        path.write_bytes(data)
    except (OSError, ET.ParseError, ValueError) as exc:
        print(pmc, exc, flush=True)


if __name__ == "__main__":
    names = []
    for arg in sys.argv[1:]:
        if arg.isnumeric():
            names.extend(search(int(arg)))
        elif arg == "frozen":
            names.extend(p["id"] for p in json.loads((ROOT/"data"/"papers.json").read_text(encoding="utf-8")))
        else:
            names.append(arg)
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        list(pool.map(fetch, dict.fromkeys(names)))
    print("cached:", len(list(CACHE.glob("*.xml"))))
