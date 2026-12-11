from __future__ import annotations

import json
import re
import sqlite3
import math
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .state import reject_json_constant, reject_secrets

MEMORY_TYPES = {
    "working",
    "episodic",
    "semantic",
    "procedural",
    "long_term",
    "context",
    "short_term",
    "experience",
    "error",
    "capability",
}
_TOKEN = re.compile(r"[a-z0-9_]{2,}", re.I)
_STOP_WORDS = {"a", "an", "and", "are", "for", "from", "in", "is", "it", "of", "on", "or", "the", "to", "with"}


class SharedMemory:
    SCHEMA_VERSION = 2

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._connection = sqlite3.connect(self.path)
        self._connection.execute("PRAGMA foreign_keys=ON")
        try:
            self._initialize_schema()
        except Exception:
            self._connection.close()
            raise

    def _initialize_schema(self) -> None:
        self._connection.execute(
            "CREATE TABLE IF NOT EXISTS metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL)"
        )
        version_row = self._connection.execute(
            "SELECT value FROM metadata WHERE key='schema_version'"
        ).fetchone()
        if version_row is None:
            self._create_memory_table(self._connection, "memory")
            self._connection.execute(
                "INSERT INTO metadata(key, value) VALUES('schema_version', ?)",
                (str(self.SCHEMA_VERSION),),
            )
        elif version_row[0] == "1":
            self._migrate_v1()
        elif version_row[0] != str(self.SCHEMA_VERSION):
            raise ValueError(f"unsupported memory schema version: {version_row[0]}")
        self._connection.execute(
            "CREATE INDEX IF NOT EXISTS memory_category_created_idx ON memory(category, created_at)"
        )
        self._connection.execute(
            "CREATE INDEX IF NOT EXISTS memory_schema_version_idx ON memory(schema_version)"
        )
        self._connection.commit()

    @staticmethod
    def _create_memory_table(connection: sqlite3.Connection, name: str) -> None:
        allowed = ",".join(f"'{category}'" for category in sorted(MEMORY_TYPES))
        connection.execute(
            f"""CREATE TABLE {name} (
                id INTEGER PRIMARY KEY,
                schema_version INTEGER NOT NULL,
                category TEXT NOT NULL CHECK(category IN ({allowed})),
                created_at TEXT NOT NULL,
                data_json TEXT NOT NULL
            )"""
        )

    def _migrate_v1(self) -> None:
        with self._connection:
            self._create_memory_table(self._connection, "memory_v2")
            self._connection.execute(
                """INSERT INTO memory_v2(id, schema_version, category, created_at, data_json)
                   SELECT id, 2, category, created_at, data_json FROM memory"""
            )
            self._connection.execute("DROP TABLE memory")
            self._connection.execute("ALTER TABLE memory_v2 RENAME TO memory")
            self._connection.execute(
                "UPDATE metadata SET value=? WHERE key='schema_version'",
                (str(self.SCHEMA_VERSION),),
            )

    def record(self, category: str, data: dict[str, Any]) -> int:
        if category not in MEMORY_TYPES:
            raise ValueError(f"unsupported memory category: {category}")
        if not isinstance(data, dict):
            raise ValueError("memory records must be JSON objects")
        reject_secrets(data)
        encoded = json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False)
        cursor = self._connection.execute(
            "INSERT INTO memory(schema_version, category, created_at, data_json) VALUES(?,?,?,?)",
            (
                self.SCHEMA_VERSION,
                category,
                datetime.now(timezone.utc).isoformat(),
                encoded,
            ),
        )
        self._connection.commit()
        return int(cursor.lastrowid)

    def history(
        self, category: str | None = None, *, limit: int | None = None
    ) -> list[dict[str, Any]]:
        if category is not None and category not in MEMORY_TYPES:
            raise ValueError(f"unsupported memory category: {category}")
        if limit is not None and (
            isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 10000
        ):
            raise ValueError("memory history limit must be between 1 and 10000")
        query = "SELECT id, schema_version, category, created_at, data_json FROM memory"
        parameters: tuple[str, ...] = ()
        if category is not None:
            query += " WHERE category=?"
            parameters = (category,)
        query += " ORDER BY id"
        if limit is not None:
            query += " DESC LIMIT ?"
            parameters += (limit,)
            rows = list(self._connection.execute(query, parameters))
            rows.reverse()
        else:
            rows = list(self._connection.execute(query, parameters))
        records: list[dict[str, Any]] = []
        for row in rows:
            if row[1] != self.SCHEMA_VERSION:
                raise ValueError(f"unsupported memory record version: {row[1]}")
            data = json.loads(row[4], parse_constant=reject_json_constant)
            if not isinstance(data, dict):
                raise ValueError("memory record payload must be a JSON object")
            reject_secrets(data)
            records.append({
                "id": row[0],
                "schema_version": row[1],
                "category": row[2],
                "created_at": row[3],
                "data": data,
            })
        return records

    def search(
        self,
        query: str,
        *,
        categories: set[str] | None = None,
        limit: int = 8,
    ) -> list[dict[str, Any]]:
        if not isinstance(query, str) or not query.strip():
            raise ValueError("memory search query must be non-empty")
        if not 1 <= limit <= 100:
            raise ValueError("memory search limit must be between 1 and 100")
        if categories is not None and (
            not isinstance(categories, set) or not categories.issubset(MEMORY_TYPES)
        ):
            raise ValueError("memory search contains an unsupported category")
        query_terms = {
            term.lower() for term in _TOKEN.findall(query) if term.lower() not in _STOP_WORDS
        }
        if not query_terms:
            return []
        candidates = self.history(limit=1000)
        if categories is not None:
            candidates = [item for item in candidates if item["category"] in categories]
        scored: list[tuple[float, dict[str, Any]]] = []
        for item in candidates:
            text = json.dumps(item["data"], ensure_ascii=False, sort_keys=True).lower()
            terms = _TOKEN.findall(text)
            frequencies: dict[str, int] = {}
            for term in terms:
                frequencies[term] = frequencies.get(term, 0) + 1
            overlap = query_terms.intersection(frequencies)
            if not overlap:
                continue
            score = sum(1.0 + math.log(frequencies[term]) for term in overlap)
            score /= math.sqrt(max(1, len(terms)))
            scored.append((score, item))
        scored.sort(key=lambda pair: (-pair[0], -pair[1]["id"]))
        return [
            {**item, "similarity": round(score, 6)}
            for score, item in scored[:limit]
        ]

    def consolidate(
        self,
        source_ids: list[int],
        *,
        target_type: str = "long_term",
    ) -> list[int]:
        if target_type not in {"semantic", "procedural", "long_term"}:
            raise ValueError("consolidation target must be semantic, procedural, or long_term")
        if not source_ids or len(set(source_ids)) != len(source_ids):
            raise ValueError("consolidation requires unique source record ids")
        records = {record["id"]: record for record in self.history()}
        missing = set(source_ids) - records.keys()
        if missing:
            raise KeyError(f"unknown source memory record ids: {sorted(missing)}")
        return [
            self.record(
                target_type,
                {
                    "source_record_id": source_id,
                    "source_type": records[source_id]["category"],
                    "content": records[source_id]["data"],
                },
            )
            for source_id in source_ids
        ]

    def backup(self, destination: str | Path) -> None:
        target = Path(destination)
        target.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(target)) as output:
            self._connection.backup(output)

    def integrity_check(self) -> str:
        rows = self._connection.execute("PRAGMA integrity_check").fetchall()
        if rows != [("ok",)]:
            return "; ".join(str(row[0]) for row in rows)
        return "ok"

    def record_unique(
        self,
        category: str,
        data: dict[str, Any],
        *,
        provenance: dict[str, Any],
    ) -> int:
        if not isinstance(provenance, dict) or not provenance:
            raise ValueError("unique memory records require explicit provenance")
        candidate = {**data, "provenance": provenance}
        encoded = json.dumps(candidate, sort_keys=True, separators=(",", ":"), allow_nan=False)
        for record in self.history(category, limit=1000):
            existing = json.dumps(
                record["data"], sort_keys=True, separators=(",", ":"), allow_nan=False
            )
            if existing == encoded:
                return record["id"]
        return self.record(category, candidate)

    def enforce_retention(self, limits: dict[str, int]) -> dict[str, int]:
        if not isinstance(limits, dict) or set(limits) - MEMORY_TYPES:
            raise ValueError("retention limits must map supported categories")
        if any(
            isinstance(limit, bool) or not isinstance(limit, int) or limit < 1
            for limit in limits.values()
        ):
            raise ValueError("retention limits must be positive integers")
        removed: dict[str, int] = {}
        with self._connection:
            for category, maximum in limits.items():
                self._connection.execute(
                    """DELETE FROM memory WHERE category=? AND id NOT IN
                       (SELECT id FROM memory WHERE category=? ORDER BY id DESC LIMIT ?)""",
                    (category, category, maximum),
                )
                removed[category] = self._connection.execute(
                    "SELECT changes()"
                ).fetchone()[0]
        return removed

    @classmethod
    def restore(cls, source: str | Path, destination: str | Path) -> "SharedMemory":
        source_path = Path(source)
        if not source_path.is_file():
            raise FileNotFoundError(source_path)
        with closing(sqlite3.connect(source_path)) as connection:
            result = connection.execute("PRAGMA integrity_check").fetchone()
            if result != ("ok",):
                raise ValueError("memory backup failed SQLite integrity check")
        with closing(sqlite3.connect(source_path)) as original, closing(
            sqlite3.connect(destination)
        ) as target:
            original.backup(target)
        return cls(destination)

    def close(self) -> None:
        self._connection.close()

    def __enter__(self) -> "SharedMemory":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()
