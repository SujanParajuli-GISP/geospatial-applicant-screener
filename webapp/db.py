"""Tiny SQLite store (same approach as the CRM app): one row per evaluated application."""
from __future__ import annotations

import json
import sqlite3

from flask import current_app, g

SCHEMA = """
CREATE TABLE IF NOT EXISTS applications (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at     TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    name           TEXT NOT NULL,
    files          TEXT NOT NULL,
    engine         TEXT NOT NULL,
    score          REAL NOT NULL,
    recommendation TEXT NOT NULL,
    decision       TEXT NOT NULL,          -- advance | review | decline
    rubric_hash    TEXT NOT NULL,
    data_json      TEXT NOT NULL,          -- every metric (see geospatial_screener.serialize)
    report_md      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_app_decision ON applications(decision);
CREATE INDEX IF NOT EXISTS idx_app_score ON applications(score);
"""


def get_db() -> sqlite3.Connection:
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.executescript(SCHEMA)
    return g.db


def close_db(_exc=None) -> None:
    db = g.pop("db", None)
    if db is not None:
        db.close()


def save_application(name: str, files: list[str], data: dict, report_md: str) -> int:
    db = get_db()
    d = data["decision"]
    cur = db.execute(
        "INSERT INTO applications (name, files, engine, score, recommendation, decision, rubric_hash, data_json, report_md)"
        " VALUES (?,?,?,?,?,?,?,?,?)",
        (name, json.dumps(files), data["meta"]["engine"], d["score"], d["recommendation"], d["key"],
         data["meta"]["rubric_hash"], json.dumps(data), report_md))
    db.commit()
    return cur.lastrowid


def get_application(app_id: int):
    return get_db().execute("SELECT * FROM applications WHERE id = ?", (app_id,)).fetchone()


def delete_application(app_id: int) -> None:
    db = get_db()
    db.execute("DELETE FROM applications WHERE id = ?", (app_id,))
    db.commit()


def list_applications(decision: str | None = None, q: str | None = None, sort: str = "new"):
    sql = "SELECT id, created_at, name, files, engine, score, recommendation, decision FROM applications WHERE 1=1"
    args: list = []
    if decision in ("advance", "review", "decline"):
        sql += " AND decision = ?"
        args.append(decision)
    if q:
        sql += " AND (name LIKE ? OR files LIKE ?)"
        args += [f"%{q}%", f"%{q}%"]
    sql += {"score": " ORDER BY score DESC", "name": " ORDER BY name COLLATE NOCASE"}.get(sort, " ORDER BY id DESC")
    return get_db().execute(sql, args).fetchall()


def counts() -> dict:
    rows = get_db().execute("SELECT decision, COUNT(*) n FROM applications GROUP BY decision").fetchall()
    c = {r["decision"]: r["n"] for r in rows}
    return {"advance": c.get("advance", 0), "review": c.get("review", 0), "decline": c.get("decline", 0),
            "total": sum(c.values())}
