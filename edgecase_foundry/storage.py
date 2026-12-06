"""SQLite persistence for generation history."""

from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from .models import GenerationReport

DEFAULT_DB = Path(os.getenv("EDGECASE_DB", Path(__file__).resolve().parent.parent / "data" / "edgecase_foundry.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at  TEXT NOT NULL,
    system_name TEXT NOT NULL,
    provider    TEXT NOT NULL,
    model       TEXT NOT NULL,
    num_cases   INTEGER NOT NULL,
    critical    INTEGER NOT NULL,
    report_json TEXT NOT NULL
);
"""


class Storage:
    def __init__(self, path: str | Path = DEFAULT_DB):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._conn() as con:
            con.executescript(SCHEMA)

    @contextmanager
    def _conn(self):
        con = sqlite3.connect(self.path)
        con.row_factory = sqlite3.Row
        try:
            yield con
            con.commit()
        finally:
            con.close()

    def save(self, report: GenerationReport) -> int:
        critical = sum(1 for c in report.test_cases if c.risk_level.value == "Critical")
        with self._conn() as con:
            if report.run_id is not None:
                con.execute(
                    "UPDATE runs SET report_json=?, num_cases=?, critical=? WHERE id=?",
                    (report.model_dump_json(), len(report.test_cases), critical, report.run_id),
                )
                return report.run_id
            cur = con.execute(
                "INSERT INTO runs (created_at, system_name, provider, model, num_cases, critical, report_json) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (report.created_at.isoformat(), report.analysis.system_name, report.settings.provider,
                 report.settings.model, len(report.test_cases), critical, "{}"),
            )
            run_id = int(cur.lastrowid)
            report.run_id = run_id
            con.execute("UPDATE runs SET report_json=? WHERE id=?", (report.model_dump_json(), run_id))
            return run_id

    def list_runs(self, limit: int = 50) -> list[dict]:
        with self._conn() as con:
            rows = con.execute(
                "SELECT id, created_at, system_name, provider, model, num_cases, critical FROM runs "
                "ORDER BY id DESC LIMIT ?", (limit,),
            ).fetchall()
        return [dict(r) for r in rows]

    def load(self, run_id: int) -> GenerationReport | None:
        with self._conn() as con:
            row = con.execute("SELECT report_json FROM runs WHERE id=?", (run_id,)).fetchone()
        return GenerationReport.model_validate_json(row["report_json"]) if row else None

    def delete(self, run_id: int) -> None:
        with self._conn() as con:
            con.execute("DELETE FROM runs WHERE id=?", (run_id,))

    def trend(self, limit: int = 12) -> list[dict]:
        """Per-run risk counts (oldest first) for the history charts."""
        with self._conn() as con:
            rows = con.execute(
                "SELECT id, created_at, system_name, report_json FROM runs ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        out = []
        for r in reversed(rows):
            try:
                report = GenerationReport.model_validate_json(r["report_json"])
            except Exception:
                continue
            counts = {lv: 0 for lv in ("Critical", "High", "Medium", "Low")}
            for c in report.test_cases:
                counts[c.risk_level.value] += 1
            reviewed = sum(c.status != "New" for c in report.test_cases)
            out.append({"id": r["id"], "created_at": r["created_at"], "system_name": r["system_name"],
                        "total": len(report.test_cases), "reviewed": reviewed,
                        "avg_score": round(sum(c.risk_score for c in report.test_cases) / max(1, len(report.test_cases)), 1),
                        **counts})
        return out
