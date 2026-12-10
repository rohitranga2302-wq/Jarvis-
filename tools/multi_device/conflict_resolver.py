"""
Conflict Resolution for Jarvis Multi-Device SQLite Sync
Implements last-write-wins with vector clocks for SQLite database conflicts.
"""

import json
import logging
import os
import shutil
import sqlite3
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Any

logger = logging.getLogger(__name__)


@dataclass
class VectorClock:
    """Vector clock for tracking causality across devices."""

    clocks: Dict[str, int] = field(default_factory=dict)

    def increment(self, device_id: str):
        """Increment clock for a device."""
        self.clocks[device_id] = self.clocks.get(device_id, 0) + 1

    def merge(self, other: "VectorClock"):
        """Merge with another vector clock (take max of each)."""
        for device_id, timestamp in other.clocks.items():
            self.clocks[device_id] = max(self.clocks.get(device_id, 0), timestamp)

    def happens_before(self, other: "VectorClock") -> bool:
        """Check if self happens before other (strictly)."""
        at_least_one_less = False
        for device_id, timestamp in other.clocks.items():
            if self.clocks.get(device_id, 0) > timestamp:
                return False
            if self.clocks.get(device_id, 0) < timestamp:
                at_least_one_less = True
        return at_least_one_less

    def concurrent_with(self, other: "VectorClock") -> bool:
        """Check if clocks are concurrent (neither happens before the other)."""
        return not self.happens_before(other) and not other.happens_before(self)

    def to_dict(self) -> Dict[str, int]:
        return self.clocks.copy()

    @classmethod
    def from_dict(cls, data: Dict[str, int]) -> "VectorClock":
        return cls(clocks=data.copy())


@dataclass
class VersionedRecord:
    """A database record with version vector."""

    data: Dict[str, Any]
    vector_clock: VectorClock
    device_id: str
    timestamp: float

    def to_dict(self) -> Dict:
        return {
            "data": self.data,
            "vector_clock": self.vector_clock.to_dict(),
            "device_id": self.device_id,
            "timestamp": self.timestamp,
        }

    @classmethod
    def from_dict(cls, data: Dict) -> "VersionedRecord":
        return cls(
            data=data["data"],
            vector_clock=VectorClock.from_dict(data["vector_clock"]),
            device_id=data["device_id"],
            timestamp=data["timestamp"],
        )


class ConflictResolver:
    """
    Resolves conflicts in SQLite databases synced via Syncthing.
    Uses last-write-wins with vector clocks for causality detection.
    """

    def __init__(self, db_path: str, device_id: str, sync_dir: str):
        self.db_path = Path(db_path)
        self.device_id = device_id
        self.sync_dir = Path(sync_dir)
        self.metadata_dir = self.sync_dir / ".conflict_metadata"
        self.metadata_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._vector_clocks: Dict[str, VectorClock] = {}  # table -> VectorClock
        self._load_metadata()

    def _load_metadata(self):
        """Load vector clocks from metadata files."""
        with self._lock:
            for meta_file in self.metadata_dir.glob("*.json"):
                table_name = meta_file.stem
                try:
                    with open(meta_file, "r") as f:
                        data = json.load(f)
                    self._vector_clocks[table_name] = VectorClock.from_dict(data)
                except Exception as e:
                    logger.warning(f"Failed to load metadata for {table_name}: {e}")

    def _save_metadata(self, table_name: str):
        """Save vector clock for a table."""
        with self._lock:
            if table_name in self._vector_clocks:
                meta_file = self.metadata_dir / f"{table_name}.json"
                try:
                    with open(meta_file, "w") as f:
                        json.dump(self._vector_clocks[table_name].to_dict(), f)
                except Exception as e:
                    logger.error(f"Failed to save metadata for {table_name}: {e}")

    def _get_table_vector_clock(self, table_name: str) -> VectorClock:
        """Get or create vector clock for a table."""
        if table_name not in self._vector_clocks:
            self._vector_clocks[table_name] = VectorClock()
        return self._vector_clocks[table_name]

    def record_local_write(self, table_name: str, record_id: str, data: Dict):
        """Record a local write operation for conflict tracking."""
        with self._lock:
            vc = self._get_table_vector_clock(table_name)
            vc.increment(self.device_id)

            # Store versioned record
            record = VersionedRecord(
                data=data,
                vector_clock=vc,
                device_id=self.device_id,
                timestamp=time.time(),
            )

            # Save to metadata (per-record tracking for fine-grained resolution)
            record_file = self.metadata_dir / f"{table_name}_{record_id}.json"
            try:
                with open(record_file, "w") as f:
                    json.dump(record.to_dict(), f)
            except Exception as e:
                logger.error(f"Failed to save record metadata: {e}")

            self._save_metadata(table_name)

    def resolve_conflict(
        self,
        table_name: str,
        record_id: str,
        local_data: Dict,
        remote_data: Dict,
        remote_vc: VectorClock,
        remote_device_id: str,
    ) -> Tuple[Dict, bool]:
        """
        Resolve conflict between local and remote versions.
        Returns (resolved_data, is_local_winner).
        """
        with self._lock:
            local_vc = self._get_table_vector_clock(table_name)

            # Check causality
            if local_vc.happens_before(remote_vc):
                # Remote is newer, accept remote
                logger.info(
                    f"Conflict resolved: remote newer for {table_name}.{record_id}"
                )
                local_vc.merge(remote_vc)
                local_vc.increment(self.device_id)  # Increment for our write
                self._save_metadata(table_name)
                return remote_data, False

            elif remote_vc.happens_before(local_vc):
                # Local is newer, keep local
                logger.info(
                    f"Conflict resolved: local newer for {table_name}.{record_id}"
                )
                return local_data, True

            else:
                # Concurrent - use last-write-wins by timestamp
                local_ts = self._get_record_timestamp(table_name, record_id)
                remote_ts = remote_vc.clocks.get(remote_device_id, 0)

                # Use wall-clock timestamp as tiebreaker
                local_wall = local_data.get("_synced_at", 0)
                remote_wall = remote_data.get("_synced_at", 0)

                if remote_wall > local_wall:
                    logger.info(
                        f"Conflict resolved: remote wins (LWW) for {table_name}.{record_id}"
                    )
                    local_vc.merge(remote_vc)
                    local_vc.increment(self.device_id)
                    self._save_metadata(table_name)
                    return remote_data, False
                else:
                    logger.info(
                        f"Conflict resolved: local wins (LWW) for {table_name}.{record_id}"
                    )
                    return local_data, True

    def _get_record_timestamp(self, table_name: str, record_id: str) -> float:
        """Get timestamp of local record from metadata."""
        record_file = self.metadata_dir / f"{table_name}_{record_id}.json"
        if record_file.exists():
            try:
                with open(record_file, "r") as f:
                    data = json.load(f)
                return data.get("timestamp", 0)
            except Exception:
                pass
        return 0

    def merge_databases(
        self, remote_db_path: str, tables: List[str] = None
    ) -> Dict[str, int]:
        """
        Merge remote database into local, resolving conflicts.
        Returns stats: {table: records_merged}.
        """
        stats = {}

        if not os.path.exists(remote_db_path):
            logger.warning(f"Remote database not found: {remote_db_path}")
            return stats

        local_conn = sqlite3.connect(self.db_path)
        remote_conn = sqlite3.connect(remote_db_path)

        try:
            local_conn.row_factory = sqlite3.Row
            remote_conn.row_factory = sqlite3.Row

            if tables is None:
                # Get all tables from remote
                cursor = remote_conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
                )
                tables = [row[0] for row in cursor.fetchall()]

            for table in tables:
                merged = self._merge_table(local_conn, remote_conn, table)
                stats[table] = merged
                local_conn.commit()

        finally:
            local_conn.close()
            remote_conn.close()

        return stats

    def _merge_table(
        self,
        local_conn: sqlite3.Connection,
        remote_conn: sqlite3.Connection,
        table: str,
    ) -> int:
        """Merge a single table with conflict resolution."""
        # Get column names
        cursor = local_conn.execute(f"PRAGMA table_info({table})")
        columns = [row[1] for row in cursor.fetchall()]

        if "id" not in columns:
            logger.warning(f"Table {table} has no 'id' column, skipping")
            return 0

        # Get all remote records
        remote_cursor = remote_conn.execute(f"SELECT * FROM {table}")
        remote_records = {row["id"]: dict(row) for row in remote_cursor.fetchall()}

        # Get all local records
        local_cursor = local_conn.execute(f"SELECT * FROM {table}")
        local_records = {row["id"]: dict(row) for row in local_cursor.fetchall()}

        merged_count = 0

        for record_id, remote_data in remote_records.items():
            # Load remote vector clock
            remote_vc = self._load_remote_vector_clock(table, record_id, remote_conn)
            remote_device = remote_data.get("_device_id", "unknown")

            if record_id not in local_records:
                # New record from remote - insert
                remote_data["_device_id"] = remote_device
                remote_data["_synced_at"] = time.time()
                self._insert_record(local_conn, table, columns, remote_data)
                self.record_local_write(table, str(record_id), remote_data)
                merged_count += 1
            else:
                # Potential conflict - resolve
                local_data = local_records[record_id]

                resolved_data, local_won = self.resolve_conflict(
                    table,
                    str(record_id),
                    local_data,
                    remote_data,
                    remote_vc,
                    remote_device,
                )

                if not local_won:
                    # Update with resolved (remote) data
                    resolved_data["_device_id"] = self.device_id
                    resolved_data["_synced_at"] = time.time()
                    self._update_record(local_conn, table, columns, resolved_data)
                    self.record_local_write(table, str(record_id), resolved_data)
                    merged_count += 1

        # Handle local records not in remote (deletions or new local)
        # For now, we keep local-only records (no tombstone deletion)

        return merged_count

    def _load_remote_vector_clock(
        self, table: str, record_id: str, remote_conn: sqlite3.Connection
    ) -> VectorClock:
        """Load vector clock from remote database metadata."""
        # Try to load from remote metadata table if exists
        try:
            cursor = remote_conn.execute(
                f"SELECT vector_clock FROM _sync_metadata WHERE table_name=? AND record_id=?",
                (table, str(record_id)),
            )
            row = cursor.fetchone()
            if row:
                return VectorClock.from_dict(json.loads(row[0]))
        except Exception:
            pass

        # Fallback: create from record's _vector_clock field
        try:
            cursor = remote_conn.execute(
                f"SELECT _vector_clock FROM {table} WHERE id=?", (record_id,)
            )
            row = cursor.fetchone()
            if row and row[0]:
                return VectorClock.from_dict(json.loads(row[0]))
        except Exception:
            pass

        return VectorClock()

    def _insert_record(
        self, conn: sqlite3.Connection, table: str, columns: List[str], data: Dict
    ):
        """Insert a record into table."""
        # Ensure _synced_at and _device_id are in columns
        insert_columns = [c for c in columns if c in data]
        placeholders = ", ".join(["?"] * len(insert_columns))
        values = [data[c] for c in insert_columns]

        conn.execute(
            f"INSERT INTO {table} ({', '.join(insert_columns)}) VALUES ({placeholders})",
            values,
        )

    def _update_record(
        self, conn: sqlite3.Connection, table: str, columns: List[str], data: Dict
    ):
        """Update a record in table."""
        set_clause = ", ".join([f"{c}=?" for c in columns if c in data and c != "id"])
        values = [data[c] for c in columns if c in data and c != "id"]
        values.append(data["id"])

        conn.execute(f"UPDATE {table} SET {set_clause} WHERE id=?", values)

    def create_metadata_table(self, conn: sqlite3.Connection):
        """Create metadata table for vector clocks in the database."""
        conn.execute("""
            CREATE TABLE IF NOT EXISTS _sync_metadata (
                table_name TEXT NOT NULL,
                record_id TEXT NOT NULL,
                vector_clock TEXT NOT NULL,
                device_id TEXT NOT NULL,
                timestamp REAL NOT NULL,
                PRIMARY KEY (table_name, record_id)
            )
        """)


def create_conflict_resolver(
    db_path: str, device_id: str, sync_dir: str
) -> ConflictResolver:
    """Factory function to create conflict resolver."""
    return ConflictResolver(db_path, device_id, sync_dir)
