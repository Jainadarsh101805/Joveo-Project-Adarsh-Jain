"""SQLite-backed LangGraph BaseStore for long-term user preferences."""

from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from langgraph.store.base import (
    BaseStore,
    GetOp,
    Item,
    ListNamespacesOp,
    Op,
    PutOp,
    Result,
    SearchItem,
    SearchOp,
)


class SqliteStore(BaseStore):
    """Persistent SQLite-backed implementation of LangGraph's BaseStore."""

    def __init__(self, db_path: str | Path = ".cache/preferences.sqlite") -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS store_items (
                namespace TEXT NOT NULL,
                key TEXT NOT NULL,
                value_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                PRIMARY KEY (namespace, key)
            )
            """
        )
        self._conn.commit()

    @staticmethod
    def _ns_str(namespace: tuple[str, ...]) -> str:
        return json.dumps(list(namespace))

    @staticmethod
    def _ns_tuple(ns_str: str) -> tuple[str, ...]:
        return tuple(json.loads(ns_str))

    def batch(self, ops: Iterable[Op]) -> list[Result]:
        results: list[Result] = []
        now = datetime.now(timezone.utc)
        now_iso = now.isoformat()

        with self._lock:
            for op in ops:
                if isinstance(op, GetOp):
                    row = self._conn.execute(
                        "SELECT value_json, created_at, updated_at FROM store_items WHERE namespace=? AND key=?",
                        (self._ns_str(op.namespace), op.key),
                    ).fetchone()
                    if row is None:
                        results.append(None)
                    else:
                        results.append(
                            Item(
                                value=json.loads(row[0]),
                                key=op.key,
                                namespace=op.namespace,
                                created_at=datetime.fromisoformat(row[1]),
                                updated_at=datetime.fromisoformat(row[2]),
                            )
                        )
                elif isinstance(op, PutOp):
                    ns = self._ns_str(op.namespace)
                    if op.value is None:
                        self._conn.execute(
                            "DELETE FROM store_items WHERE namespace=? AND key=?",
                            (ns, op.key),
                        )
                    else:
                        self._conn.execute(
                            """
                            INSERT INTO store_items (namespace, key, value_json, created_at, updated_at)
                            VALUES (?, ?, ?, ?, ?)
                            ON CONFLICT(namespace, key) DO UPDATE SET
                                value_json=excluded.value_json,
                                updated_at=excluded.updated_at
                            """,
                            (ns, op.key, json.dumps(op.value), now_iso, now_iso),
                        )
                    results.append(None)
                elif isinstance(op, SearchOp):
                    prefix = self._ns_str(op.namespace_prefix)[:-1]  # strip closing ']'
                    rows = self._conn.execute(
                        "SELECT namespace, key, value_json, created_at, updated_at FROM store_items WHERE namespace LIKE ? LIMIT ? OFFSET ?",
                        (f"{prefix}%", op.limit, op.offset),
                    ).fetchall()
                    items = [
                        SearchItem(
                            namespace=self._ns_tuple(r[0]),
                            key=r[1],
                            value=json.loads(r[2]),
                            created_at=datetime.fromisoformat(r[3]),
                            updated_at=datetime.fromisoformat(r[4]),
                            score=None,
                        )
                        for r in rows
                    ]
                    results.append(items)
                elif isinstance(op, ListNamespacesOp):
                    rows = self._conn.execute(
                        "SELECT DISTINCT namespace FROM store_items LIMIT ? OFFSET ?",
                        (op.limit, op.offset),
                    ).fetchall()
                    results.append([self._ns_tuple(r[0]) for r in rows])
                else:
                    results.append(None)
            self._conn.commit()
        return results

    async def abatch(self, ops: Iterable[Op]) -> list[Result]:
        return self.batch(ops)

    def close(self) -> None:
        with self._lock:
            self._conn.close()
