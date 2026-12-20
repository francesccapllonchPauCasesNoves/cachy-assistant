import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

class AuditLogger:
    def __init__(self, db_path: Path | None = None):
        if db_path is None:
            db_path = Path.home() / ".local" / "share" / "cachy-assistant" / "audit.db"
        self.db_path = Path(db_path).expanduser()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _init_db(self) -> None:
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS audit_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts TEXT NOT NULL,
                    source TEXT NOT NULL,
                    action TEXT NOT NULL,
                    target TEXT,
                    status TEXT NOT NULL,
                    details TEXT
                )
            """)
            conn.commit()

    def log(self, source: str, action: str, status: str, target: str = "", details: Dict[str, Any] | None = None) -> None:
        ts = datetime.now(timezone.utc).isoformat()
        payload = json.dumps(details or {}, ensure_ascii=False)
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                "INSERT INTO audit_events (ts, source, action, target, status, details) VALUES (?, ?, ?, ?, ?, ?)",
                (ts, source, action, target, status, payload),
            )
            conn.commit()

    def recent(self, limit: int = 100) -> List[Dict[str, Any]]:
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT id, ts, source, action, target, status, details FROM audit_events ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]
