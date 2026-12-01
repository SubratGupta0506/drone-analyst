#!/usr/bin/env python3
"""
FrameDB: SQLite index for drone security prototype.
Maps models.Frame/DetectedObject/Alert dataclasses onto three tables
with indexes and safe parameterized queries.
"""
import sqlite3
from pathlib import Path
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

        con.execute(
            """
            CREATE TABLE IF NOT EXISTS objects(
                frame_id        INTEGER NOT NULL REFERENCES frames(frame_id),
                type            TEXT NOT NULL,
                color           TEXT,
                make            TEXT,
                activity        TEXT,
                PRIMARY KEY (frame_id, type)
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

        Re-adding the same frame_id replaces the old rows (no duplicates).
        Objects table has PRIMARY KEY (frame_id, type) so INSERT OR REPLACE deduplicates.
        Before inserting new objects, we delete existing ones for this frame_id
        to ensure a full replacement when the same frame_id is re-added.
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
        # Delete existing objects for this frame before inserting new ones
        # so that re-adding a frame fully replaces its object list
        con.execute("DELETE FROM objects WHERE frame_id = ?", (frame.frame_id,))
        for obj in objects:
            con.execute(
                """
                INSERT INTO objects
                (frame_id, type, color, make, activity)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    frame.frame_id,
                    obj.type,
                    obj.color,
                    obj.make,
                    obj.activity,
                ),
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
        """Return frames with time in [start, end) ordered by time.

        start inclusive, end exclusive - same semantics as the night rule.
        """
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
        Return all objects of given type with their details (time, location, type, color, make, activity).
        Case-insensitive match on object type.
        """
        cur = self.conn.execute(
            """
            SELECT f.time, f.location, o.type, o.color, o.make, o.activity
            FROM frames f
            JOIN objects o ON o.frame_id = f.frame_id
            WHERE o.type LIKE ?
            ORDER BY f.minutes_since_midnight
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
        return [{"frame_id": row[0], "rule": row[1], "severity": row[2], "message": row[3], "time": row[4]} for row in cur.fetchall()]

    # ------------------------------------------------------------------ row helpers

    @staticmethod
    def _row_to_frame(desc, row):
        """Convert a (description,) + tuple row into a plain dict."""
        keys = [d[0] for d in desc]
        return dict(zip(keys, row))

    # ------------------------------------------------------------------ count helpers

    def frame_count(self) -> int:
        cur = self.conn.execute("SELECT COUNT(*) FROM frames")
        return cur.fetchone()[0]

    def object_count(self) -> int:
        cur = self.conn.execute("SELECT COUNT(*) FROM objects")
        return cur.fetchone()[0]

    def alert_count(self) -> int:
        cur = self.conn.execute("SELECT COUNT(*) FROM alerts")
        return cur.fetchone()[0]

    def mark_indexed(self, frame_id: int) -> None:
        """Mark a frame as indexed in ChromaDB."""
        self.conn.execute(
            "UPDATE frames SET index_status = 'indexed' WHERE frame_id = ?",
            (frame_id,)
        )
        self.conn.commit()

    def clear_alerts_objects(self) -> None:
        """
        Clear alerts and objects tables, reset frames index_status to 'pending'.
        Called at start of each run to ensure clean state.
        """
        self.conn.execute("DELETE FROM alerts")
        self.conn.execute("DELETE FROM objects")
        self.conn.execute("UPDATE frames SET index_status = 'pending'")
        self.conn.commit()

    def pending_count(self) -> int:
        """Count frames still pending indexing."""
        cur = self.conn.execute("SELECT COUNT(*) FROM frames WHERE index_status = 'pending'")
        return cur.fetchone()[0]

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

    # Delete old DB for clean demo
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

    # --- get_alerts("HIGH") ---
    print("=== HIGH Alerts ===")
    for row in db.get_alerts("HIGH"):
        print(f"  {row['time']}  {row['rule']}  {row['message']}")

    # --- alert counts by severity ---
    print("\n=== Alert counts ===")
    for sev in ["HIGH", "MEDIUM", "LOW"]:
        rows = db.get_alerts(sev)
        print(f"  {sev}: {len(rows)}")

    db.close()