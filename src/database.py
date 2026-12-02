#!/usr/bin/env python3
"""
FrameDB: SQLite index for drone security prototype.
Maps models.Frame/DetectedObject/Alert dataclasses onto three tables
with indexes and safe parameterized queries.
"""
import sqlite3
from typing import Dict, List, Optional

from models import Frame, DetectedObject, Alert


class FrameDB:
    """SQLite index for frames, detected objects, and alerts."""

    def __init__(self, path: str = ":memory:"):
        self.path = path
        self.conn = sqlite3.connect(self.path)
        self.conn.execute("PRAGMA journal_mode=WAL")
        self._create_tables()
        self.conn.commit()

    # ------------------------------------------------------------------ table creation

    def _create_tables(self) -> None:
        """Create tables and indexes if they do not already exist."""
        con = self.conn
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS frames(
                frame_id      INTEGER PRIMARY KEY,
                time          TEXT NOT NULL,
                minutes_since_midnight INTEGER NOT NULL,
                location      TEXT NOT NULL,
                altitude      REAL NOT NULL,
                x             REAL NOT NULL,
                y             REAL NOT NULL,
                description   TEXT NOT NULL,
                index_status  TEXT NOT NULL DEFAULT 'pending'
            )
            """
        )
        con.execute(
            "CREATE INDEX IF NOT EXISTS ix_frames_minutes ON frames(minutes_since_midnight)"
        )
        con.execute(
            "CREATE INDEX IF NOT EXISTS ix_frames_location ON frames(location COLLATE NOCASE)"
        )

        # Migration: an older objects table (key = frame_id + type) crashed when one frame
        # held two objects of the same type. objects is derived data (main.py rebuilds it),
        # so an old-schema table is simply dropped and recreated.
        cols = [r[1] for r in con.execute("PRAGMA table_info(objects)").fetchall()]
        if cols and "obj_index" not in cols:
            con.execute("DROP TABLE objects")

        con.execute(
            """
            CREATE TABLE IF NOT EXISTS objects(
                frame_id        INTEGER NOT NULL REFERENCES frames(frame_id),
                obj_index       INTEGER NOT NULL,
                type            TEXT NOT NULL,
                color           TEXT,
                make            TEXT,
                activity        TEXT,
                PRIMARY KEY (frame_id, obj_index)
            )
            """
        )
        con.execute(
            "CREATE INDEX IF NOT EXISTS ix_objects_type ON objects(type COLLATE NOCASE)"
        )

        # alerts uses (frame_id, rule) as primary key for idempotent upserts
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS alerts(
                frame_id        INTEGER NOT NULL REFERENCES frames(frame_id),
                rule            TEXT NOT NULL,
                severity        TEXT NOT NULL,
                message         TEXT NOT NULL,
                time            TEXT NOT NULL,
                PRIMARY KEY (frame_id, rule)
            )
            """
        )

    # ------------------------------------------------------------------ core methods

    def add_frame(self, frame: Frame, objects: List[DetectedObject]) -> None:
        """Insert one frame and its detected objects in a single transaction.

        Re-adding the same frame_id replaces the frame row and ALL its objects.
        Each object is keyed by its position (obj_index), so a frame may hold
        several objects of the same type (for example two cars).
        """
        con = self.conn
        con.execute(
            """
            INSERT OR REPLACE INTO frames
            (frame_id, time, minutes_since_midnight, location, altitude, x, y, description)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                frame.frame_id,
                frame.time,
                frame.minutes,
                frame.location,
                frame.altitude_m,
                frame.x,
                frame.y,
                frame.description,
            ),
        )
        con.execute("DELETE FROM objects WHERE frame_id = ?", (frame.frame_id,))
        con.executemany(
            """
            INSERT INTO objects (frame_id, obj_index, type, color, make, activity)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            [
                (frame.frame_id, i, o.type, o.color, o.make, o.activity)
                for i, o in enumerate(objects)
            ],
        )
        con.commit()

    def add_alert(self, alert: Alert) -> None:
        """Insert one alert row. Uses (frame_id, rule) as key for idempotent upserts."""
        con = self.conn
        con.execute(
            """
            INSERT OR REPLACE INTO alerts
            (frame_id, rule, severity, message, time)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                alert.frame_id,
                alert.rule,
                alert.severity,
                alert.message,
                alert.time,
            ),
        )
        con.commit()

    # ------------------------------------------------------------------ query methods

    def by_time(self, start: str, end: str) -> List[Dict]:
        """Return frames with time in [start, end) ordered by time."""
        cur = self.conn.execute(
            """
            SELECT frame_id, time, minutes_since_midnight, location, altitude, x, y, description
            FROM frames
            WHERE time >= ? AND time < ?
            ORDER BY minutes_since_midnight
            """,
            (start, end),
        )
        return [self._row_to_frame(cur.description, row) for row in cur.fetchall()]

    def by_object(self, type: str) -> List[Dict]:
        """Return frames (as dicts) containing the given object type, case-insensitive."""
        cur = self.conn.execute(
            """
            SELECT DISTINCT f.frame_id, f.time, f.minutes_since_midnight, f.location,
                   f.altitude, f.x, f.y, f.description
            FROM frames f
            JOIN objects o ON o.frame_id = f.frame_id
            WHERE o.type LIKE ?
            ORDER BY f.minutes_since_midnight
            """,
            (f"%{type.lower()}%",),
        )
        return [self._row_to_frame(cur.description, row) for row in cur.fetchall()]

    def get_objects_by_type(self, type: str) -> List[Dict]:
        """
        Return all objects of given type with their details
        (time, location, type, color, make, activity). Case-insensitive match.
        """
        cur = self.conn.execute(
            """
            SELECT f.time, f.location, o.type, o.color, o.make, o.activity
            FROM frames f
            JOIN objects o ON o.frame_id = f.frame_id
            WHERE o.type LIKE ?
            ORDER BY f.minutes_since_midnight, o.obj_index
            """,
            (f"%{type.lower()}%",),
        )
        return [dict(zip([d[0] for d in cur.description], row)) for row in cur.fetchall()]

    def by_location(self, name: str) -> List[Dict]:
        """Return frames at the given location, case-insensitive."""
        cur = self.conn.execute(
            """
            SELECT frame_id, time, minutes_since_midnight, location, altitude, x, y, description
            FROM frames
            WHERE location LIKE ?
            ORDER BY minutes_since_midnight
            """,
            (f"%{name.lower()}%",),
        )
        return [self._row_to_frame(cur.description, row) for row in cur.fetchall()]

    def by_object_and_time(self, type: str, start: str, end: str) -> List[Dict]:
        """Return frames containing the given object type within the time range [start, end)."""
        cur = self.conn.execute(
            """
            SELECT DISTINCT f.frame_id, f.time, f.minutes_since_midnight, f.location,
                   f.altitude, f.x, f.y, f.description
            FROM frames f
            JOIN objects o ON o.frame_id = f.frame_id
            WHERE o.type LIKE ?
              AND f.time >= ?
              AND f.time < ?
            ORDER BY f.minutes_since_midnight
            """,
            (f"%{type.lower()}%", start, end),
        )
        return [self._row_to_frame(cur.description, row) for row in cur.fetchall()]

    def get_alerts(self, severity: Optional[str] = None) -> List[Dict]:
        """Return alerts, optionally filtered by severity (HIGH/MEDIUM/LOW), ordered by time."""
        if severity:
            cur = self.conn.execute(
                """
                SELECT frame_id, rule, severity, message, time
                FROM alerts
                WHERE severity = ?
                ORDER BY time
                """,
                (severity,),
            )
        else:
            cur = self.conn.execute(
                """
                SELECT frame_id, rule, severity, message, time
                FROM alerts
                ORDER BY time
                """
            )
        return [
            {"frame_id": row[0], "rule": row[1], "severity": row[2],
             "message": row[3], "time": row[4]}
            for row in cur.fetchall()
        ]

    # ------------------------------------------------------------------ row helpers

    @staticmethod
    def _row_to_frame(desc, row):
        """Convert a cursor row into a plain dict."""
        keys = [d[0] for d in desc]
        return dict(zip(keys, row))

    # ------------------------------------------------------------------ count helpers

    def frame_count(self) -> int:
        return self.conn.execute("SELECT COUNT(*) FROM frames").fetchone()[0]

    def object_count(self) -> int:
        return self.conn.execute("SELECT COUNT(*) FROM objects").fetchone()[0]

    def alert_count(self) -> int:
        return self.conn.execute("SELECT COUNT(*) FROM alerts").fetchone()[0]

    def mark_indexed(self, frame_id: int) -> None:
        """Mark a frame as indexed in ChromaDB."""
        self.conn.execute(
            "UPDATE frames SET index_status = 'indexed' WHERE frame_id = ?",
            (frame_id,),
        )
        self.conn.commit()

    def clear_alerts_objects(self) -> None:
        """Clear alerts and objects, reset frames index_status to 'pending'."""
        self.conn.execute("DELETE FROM alerts")
        self.conn.execute("DELETE FROM objects")
        self.conn.execute("UPDATE frames SET index_status = 'pending'")
        self.conn.commit()

    def pending_count(self) -> int:
        """Count frames still pending indexing."""
        return self.conn.execute(
            "SELECT COUNT(*) FROM frames WHERE index_status = 'pending'"
        ).fetchone()[0]

    def close(self) -> None:
        self.conn.close()


# ------------------------------------------------------------------ demo

if __name__ == "__main__":
    from pipeline import load_frames, extract_objects
    from alerts import AlertEngine
    from pathlib import Path

    base = Path(__file__).resolve().parent.parent
    data_path = base / "data" / "sample_data.json"
    db_path = base / "data" / "demo.db"

    if db_path.exists():
        db_path.unlink()

    db = FrameDB(str(db_path))
    frames = load_frames(str(data_path))
    engine = AlertEngine()

    for fr in frames:
        objs = extract_objects(fr.description)
        db.add_frame(fr, objs)
        alert = engine.process(fr, objs)
        if alert:
            db.add_alert(alert)

    print("=== HIGH Alerts ===")
    for row in db.get_alerts("HIGH"):
        print(f"  {row['time']}  {row['rule']}  {row['message']}")

    print("\n=== Alert counts ===")
    for sev in ["HIGH", "MEDIUM", "LOW"]:
        print(f"  {sev}: {len(db.get_alerts(sev))}")

    db.close()