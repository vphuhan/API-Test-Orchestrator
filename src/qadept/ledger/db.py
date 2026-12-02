"""Mở file SQLite của ledger và tạo lược đồ (docs/tech/02-ledger-schema.md mục 1 và 2)."""
import sqlite3
from pathlib import Path

SCHEMA_VERSION = 1

EVENTS = """
CREATE TABLE IF NOT EXISTS events (
  seq      INTEGER PRIMARY KEY,
  ts       TEXT NOT NULL,
  campaign TEXT,
  kind     TEXT NOT NULL,
  actor    TEXT NOT NULL,
  ref      TEXT,
  attempt  INTEGER,
  payload  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""

# Bảng trạng thái: dựng từ event, xóa đi dựng lại được. Cột JSON lưu dạng TEXT.
STATE = {
    "campaigns": """CREATE TABLE IF NOT EXISTS campaigns (
        id TEXT PRIMARY KEY, goal TEXT, status TEXT, budget TEXT, autonomy_rev TEXT, snapshot_id TEXT,
        started TEXT, ended TEXT, last_seq INTEGER)""",
    "areas": """CREATE TABLE IF NOT EXISTS areas (
        id TEXT PRIMARY KEY, name TEXT, operations TEXT, map_path TEXT, risk TEXT, budget_share REAL,
        last_seq INTEGER)""",
    "units": """CREATE TABLE IF NOT EXISTS units (
        id TEXT PRIMARY KEY, area TEXT, subject_kind TEXT, subject TEXT, aspect TEXT, expectation TEXT,
        origin TEXT, risk TEXT, priority INTEGER, status TEXT, basis TEXT, conclusion TEXT, last_seq INTEGER)""",
    "expectations": """CREATE TABLE IF NOT EXISTS expectations (
        id TEXT PRIMARY KEY, quote TEXT, source_path TEXT, source_line INTEGER, source_hash TEXT, kind TEXT,
        status TEXT, revision INTEGER, last_seq INTEGER)""",
    "tasks": """CREATE TABLE IF NOT EXISTS tasks (
        id TEXT PRIMARY KEY, campaign TEXT, role TEXT, units TEXT, budget TEXT, status TEXT, attempt INTEGER,
        lease_until TEXT, session TEXT, parent TEXT, last_seq INTEGER)""",
    "sessions": """CREATE TABLE IF NOT EXISTS sessions (
        id TEXT PRIMARY KEY, task TEXT, role TEXT, model TEXT, auth_mode TEXT, container TEXT, workdir TEXT,
        started TEXT, ended TEXT, exit_code INTEGER, cost_usd REAL, turns INTEGER, limited_until TEXT,
        last_seq INTEGER)""",
    "tests": """CREATE TABLE IF NOT EXISTS tests (
        name TEXT PRIMARY KEY, units TEXT, kind TEXT, spec_path TEXT, spec TEXT, regression INTEGER, last_result TEXT,
        last_run TEXT, last_seq INTEGER)""",
    "findings": """CREATE TABLE IF NOT EXISTS findings (
        id TEXT PRIMARY KEY, units TEXT, tests TEXT, expectation TEXT, title TEXT, observed TEXT, status TEXT,
        classification TEXT, confidence TEXT, minimal_chain TEXT, human_status TEXT, retest TEXT, note TEXT, detail TEXT,
        last_seq INTEGER)""",
    "knowledge": """CREATE TABLE IF NOT EXISTS knowledge (
        id TEXT PRIMARY KEY, kind TEXT, scope TEXT, text TEXT, source TEXT, basis TEXT, status TEXT,
        last_seq INTEGER)""",
    "decisions": """CREATE TABLE IF NOT EXISTS decisions (
        id TEXT PRIMARY KEY, kind TEXT, level TEXT, question TEXT, "default" TEXT, status TEXT, resolution TEXT,
        actor TEXT, last_seq INTEGER)""",
    "decision_units": """CREATE TABLE IF NOT EXISTS decision_units (
        decision TEXT, unit TEXT, PRIMARY KEY (decision, unit))""",
    "clarifications": """CREATE TABLE IF NOT EXISTS clarifications (
        id TEXT PRIMARY KEY, campaign TEXT, area TEXT, aspect TEXT, resource TEXT, question TEXT, status TEXT,
        answer TEXT, decision TEXT, raised_seq INTEGER, last_seq INTEGER)""",
    "clarification_units": """CREATE TABLE IF NOT EXISTS clarification_units (
        clarification TEXT, unit TEXT, PRIMARY KEY (clarification, unit))""",
    "objects": """CREATE TABLE IF NOT EXISTS objects (
        id TEXT PRIMARY KEY, kind TEXT, url TEXT, session TEXT, zone TEXT, created_seq INTEGER, deleted INTEGER,
        last_seq INTEGER)""",
}


def connect(path):
    """Mở (hoặc tạo) ledger. Trả kết nối có row_factory dạng dict-like."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), isolation_level=None)  # tự quản lý transaction bằng BEGIN/COMMIT
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=OFF")
    conn.executescript(EVENTS)
    for ddl in STATE.values():
        conn.execute(ddl)
    row = conn.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()
    if row is None:
        conn.execute("INSERT INTO meta(key, value) VALUES ('schema_version', ?)", (str(SCHEMA_VERSION),))
    elif int(row["value"]) != SCHEMA_VERSION:
        raise RuntimeError(f"ledger có schema_version {row['value']}, code cần {SCHEMA_VERSION}: cần migration")
    return conn
