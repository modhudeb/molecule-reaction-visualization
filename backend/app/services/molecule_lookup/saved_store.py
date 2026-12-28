"""Persistent SQLite storage for saved molecular structures and reaction equations."""

from contextlib import closing
from datetime import datetime, timezone
import json
import logging
import os
import sqlite3
import threading
from typing import Any, Dict, List, Optional
import uuid

logger = logging.getLogger(__name__)

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "data")
SAVED_FILE = os.path.join(DATA_DIR, "saved_compounds.json")
DB_FILE = os.path.join(DATA_DIR, "saved_compounds.db")

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS saved_compounds (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    formula TEXT NOT NULL,
    smiles TEXT NOT NULL,
    equation TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT '',
    structure_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_saved_formula
    ON saved_compounds (formula COLLATE NOCASE);
CREATE INDEX IF NOT EXISTS idx_saved_name
    ON saved_compounds (name COLLATE NOCASE);
CREATE INDEX IF NOT EXISTS idx_saved_smiles
    ON saved_compounds (smiles COLLATE NOCASE);
CREATE INDEX IF NOT EXISTS idx_saved_equation
    ON saved_compounds (equation COLLATE NOCASE);

CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""

_MIGRATED_KEY = "legacy_json_migrated"


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _get_db_path() -> str:
    return os.path.abspath(DB_FILE)


def _get_legacy_json_path() -> str:
    return os.path.abspath(SAVED_FILE)


_INIT_LOCK = threading.Lock()
_INITIALIZED_DB_PATHS: set = set()


def _connect() -> sqlite3.Connection:
    db_path = _get_db_path()
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    conn = sqlite3.connect(db_path, timeout=5.0, autocommit=True)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA busy_timeout = 5000;")
        if db_path not in _INITIALIZED_DB_PATHS or not os.path.exists(db_path):
            with _INIT_LOCK:
                if db_path not in _INITIALIZED_DB_PATHS or not os.path.exists(db_path):
                    mode_row = conn.execute("PRAGMA journal_mode;").fetchone()
                    if not mode_row or str(mode_row[0]).lower() != "wal":
                        conn.execute("PRAGMA journal_mode = WAL;")
                    conn.execute("PRAGMA synchronous = NORMAL;")
                    conn.executescript(_SCHEMA_SQL)
                    _migrate_legacy_json_if_needed(conn)
                    _INITIALIZED_DB_PATHS.add(db_path)
    except Exception:
        conn.close()
        raise
    return conn


def _migrate_legacy_json_if_needed(conn: sqlite3.Connection) -> None:
    """One-time non-destructive import from legacy saved_compounds.json."""
    flag_row = conn.execute(
        "SELECT value FROM meta WHERE key = ?",
        (_MIGRATED_KEY,),
    ).fetchone()
    if flag_row is not None and flag_row["value"] == "1":
        return

    legacy_path = _get_legacy_json_path()
    conn.execute("BEGIN IMMEDIATE")
    try:
        flag_row = conn.execute(
            "SELECT value FROM meta WHERE key = ?",
            (_MIGRATED_KEY,),
        ).fetchone()
        if flag_row is not None and flag_row["value"] == "1":
            conn.execute("COMMIT")
            return

        count = conn.execute("SELECT COUNT(*) FROM saved_compounds").fetchone()[0]
        if count > 0:
            conn.execute(
                "INSERT OR REPLACE INTO meta (key, value) VALUES (?, '1')",
                (_MIGRATED_KEY,),
            )
            conn.execute("COMMIT")
            return

        if not os.path.exists(legacy_path):
            conn.execute(
                "INSERT OR REPLACE INTO meta (key, value) VALUES (?, '1')",
                (_MIGRATED_KEY,),
            )
            conn.execute("COMMIT")
            return

        try:
            with open(legacy_path, "r", encoding="utf-8") as f:
                items = json.load(f)
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            logger.warning("Failed to read legacy saved compounds JSON %s: %s", legacy_path, exc)
            conn.execute("ROLLBACK")
            return

        if not isinstance(items, list):
            logger.warning("Legacy saved compounds JSON %s is not a list; skipping migration", legacy_path)
            conn.execute("ROLLBACK")
            return

        batch_ts = _utc_now_iso()
        # Legacy JSON stored newest first; insert oldest first so newest gets highest rowid.
        for raw in reversed(items):
            if not isinstance(raw, dict):
                logger.warning("Skipping non-dict entry during legacy JSON migration: %r", raw)
                continue
            entry_id = str(raw.get("id") or f"saved-{uuid.uuid4().hex[:8]}")
            name = str(raw.get("name") or "")
            formula = str(raw.get("formula") or "")
            smiles = str(raw.get("smiles") or "")
            equation = str(raw.get("equation") or "")
            notes = str(raw.get("notes") or "")
            structure_json = json.dumps(raw.get("structure"))
            created_at = raw.get("created_at")
            if not isinstance(created_at, str) or not created_at:
                created_at = batch_ts
            conn.execute(
                """
                INSERT OR IGNORE INTO saved_compounds
                    (id, name, formula, smiles, equation, notes, structure_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (entry_id, name, formula, smiles, equation, notes, structure_json, created_at),
            )

        conn.execute(
            "INSERT OR REPLACE INTO meta (key, value) VALUES (?, '1')",
            (_MIGRATED_KEY,),
        )
        conn.execute("COMMIT")
    except Exception:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise


def _row_to_entry(row: sqlite3.Row) -> Dict[str, Any]:
    return {
        "id": row["id"],
        "name": row["name"],
        "formula": row["formula"],
        "smiles": row["smiles"],
        "equation": row["equation"],
        "notes": row["notes"],
        "structure": json.loads(row["structure_json"]),
    }


def get_all_saved() -> List[Dict[str, Any]]:
    with closing(_connect()) as conn:
        rows = conn.execute(
            """
            SELECT id, name, formula, smiles, equation, notes, structure_json
            FROM saved_compounds
            ORDER BY created_at DESC, rowid DESC
            """
        ).fetchall()
        return [_row_to_entry(row) for row in rows]


def save_structure_entry(
    name: str,
    formula: str,
    smiles: str,
    structure: Dict[str, Any],
    equation: Optional[str] = None,
    notes: Optional[str] = None,
) -> Dict[str, Any]:
    entry_id = f"saved-{uuid.uuid4().hex[:8]}"
    entry_equation = equation or ""
    entry_notes = notes or ""
    structure_json = json.dumps(structure)
    created_at = _utc_now_iso()

    with closing(_connect()) as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            conn.execute(
                """
                INSERT INTO saved_compounds
                    (id, name, formula, smiles, equation, notes, structure_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    entry_id,
                    name,
                    formula,
                    smiles,
                    entry_equation,
                    entry_notes,
                    structure_json,
                    created_at,
                ),
            )
            conn.execute("COMMIT")
        except Exception:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise

    return {
        "id": entry_id,
        "name": name,
        "formula": formula,
        "smiles": smiles,
        "equation": entry_equation,
        "notes": entry_notes,
        "structure": structure,
    }


def clear_all_saved() -> None:
    """Clear all persistent saved compounds for a fresh start."""
    with closing(_connect()) as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            conn.execute("DELETE FROM saved_compounds")
            conn.execute(
                "INSERT OR REPLACE INTO meta (key, value) VALUES (?, '1')",
                (_MIGRATED_KEY,),
            )
            conn.execute("COMMIT")
        except Exception:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise


def delete_saved_entry(entry_id: str) -> bool:
    """Delete a specific saved entry by its ID."""
    with closing(_connect()) as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            cursor = conn.execute(
                "DELETE FROM saved_compounds WHERE id = ?",
                (entry_id,),
            )
            deleted = cursor.rowcount > 0
            conn.execute("COMMIT")
            return deleted
        except Exception:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise


def find_in_saved(query: str) -> Optional[Dict[str, Any]]:
    q = query.strip()
    if not q:
        return None
    with closing(_connect()) as conn:
        row = conn.execute(
            """
            SELECT id, name, formula, smiles, equation, notes, structure_json
            FROM saved_compounds
            WHERE id = ? COLLATE NOCASE
               OR formula = ? COLLATE NOCASE
               OR name = ? COLLATE NOCASE
               OR smiles = ? COLLATE NOCASE
               OR (equation != '' AND equation = ? COLLATE NOCASE)
            ORDER BY created_at DESC, rowid DESC
            LIMIT 1
            """,
            (q, q, q, q, q),
        ).fetchone()
        return _row_to_entry(row) if row is not None else None
