"""SQLite snapshots. Source JSON is retained so every past answer can be replayed."""
import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
LOCAL = ROOT.parent / (ROOT.name + "-local")
BUILD = LOCAL / "build"
DB = BUILD / "knowledge.sqlite"
AGENT_VERSION = "rules-1.1"
SCHEMA = """
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS runs (
 version INTEGER PRIMARY KEY, started TEXT NOT NULL, digest TEXT NOT NULL,
 agent_version TEXT NOT NULL, model TEXT, prompt TEXT, tokens INTEGER DEFAULT 0,
 retries INTEGER DEFAULT 0, injection INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS papers (
 version INTEGER REFERENCES runs, id TEXT, doi TEXT NOT NULL, record TEXT NOT NULL,
 PRIMARY KEY(version,id), UNIQUE(version,doi));
CREATE TABLE IF NOT EXISTS samples (
 version INTEGER, sid TEXT, paper TEXT, sample TEXT, process TEXT, structure TEXT,
 condition TEXT, source TEXT NOT NULL, PRIMARY KEY(version,sid),
 UNIQUE(version,paper,sample), FOREIGN KEY(version,paper) REFERENCES papers);
CREATE TABLE IF NOT EXISTS facts (
 version INTEGER, id TEXT, sid TEXT, metric TEXT, value REAL CHECK(value>0),
 unit TEXT, raw TEXT, evidence TEXT, confidence REAL CHECK(confidence BETWEEN 0 AND 1),
 agent TEXT, status TEXT CHECK(status='verified'), PRIMARY KEY(version,id),
 UNIQUE(version,sid,metric), FOREIGN KEY(version,sid) REFERENCES samples);
CREATE INDEX IF NOT EXISTS ix_fact ON facts(version,metric,value);
CREATE TABLE IF NOT EXISTS conflicts (
 version INTEGER, a TEXT, b TEXT, kind TEXT, reason TEXT, PRIMARY KEY(version,a,b),
 FOREIGN KEY(version,a) REFERENCES facts, FOREIGN KEY(version,b) REFERENCES facts);
CREATE TABLE IF NOT EXISTS events (
 seq INTEGER PRIMARY KEY, version INTEGER REFERENCES runs, time TEXT, agent TEXT,
 paper TEXT, status TEXT, detail TEXT, payload TEXT);
CREATE TABLE IF NOT EXISTS reviews (
 id INTEGER PRIMARY KEY, version INTEGER REFERENCES runs, paper TEXT, reason TEXT,
 status TEXT DEFAULT 'pending', event INTEGER REFERENCES events);
CREATE VIEW IF NOT EXISTS knowledge AS
 SELECT f.*,s.paper,s.sample,s.process,s.structure,s.condition
 FROM facts f JOIN samples s USING(version,sid) WHERE f.status='verified';
"""


def connect(path=DB, *, readonly=False):
    if readonly:
        conn = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)
        conn.execute("PRAGMA query_only=ON")
    else:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(path)
        conn.executescript(SCHEMA)
    conn.row_factory = sqlite3.Row
    return conn


def now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def dump(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def sha(obj):
    return hashlib.sha256(dump(obj).encode()).hexdigest()


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def latest(conn, version=None):
    last = conn.execute("SELECT MAX(version) FROM runs").fetchone()[0]
    if not last or (version is not None and not 1 <= version <= last):
        raise ValueError("没有该快照，请先运行 python demo.py run")
    return version or last


def records(conn, sql, args=()):
    return [dict(row) for row in conn.execute(sql, args)]


def papers(conn, version):
    return [json.loads(r[0]) for r in conn.execute(
        "SELECT record FROM papers WHERE version=? ORDER BY rowid", (version,))]


def facts(conn, version):
    rows = records(conn, "SELECT * FROM knowledge WHERE version=? ORDER BY id", (version,))
    comp = {s: json.loads(src).get("composition") for s, src in conn.execute(
        "SELECT sid,source FROM samples WHERE version=?", (version,))}
    for row in rows:
        row["composition"] = comp[row["sid"]]
        row["evidence"] = json.loads(row["evidence"])
    return rows


def event(conn, version, agent, paper, status, detail, payload=None):
    return conn.execute("INSERT INTO events VALUES(NULL,?,?,?,?,?,?,?)",
                        (version, now(), agent, paper, status, detail, dump(payload))).lastrowid


def review(conn, ticket, decision, note, actor):
    if actor != "reviewer":
        raise PermissionError("仅 reviewer 可操作复核队列")
    if decision not in ("reject", "reopen") or not note.strip():
        raise ValueError("需要 reject 或 reopen 和非空理由")
    with conn:
        row = conn.execute("SELECT * FROM reviews WHERE id=?", (ticket,)).fetchone()
        if row is None:
            raise ValueError("复核单不存在")
        old, new = ("pending", "rejected") if decision == "reject" else ("rejected", "pending")
        if not conn.execute("UPDATE reviews SET status=? WHERE id=? AND status=?",
                            (new, ticket, old)).rowcount:
            raise ValueError("当前状态不允许该操作")
        event(conn, row["version"], actor, row["paper"], decision, note, {"ticket": ticket})
