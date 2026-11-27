"""Write-Audit-Publish (WAP) staging and transactional publish-pointer manager (WI-22).

Shared by LAB-12 and DEMO-02 on native DuckDB 1.1.3:
- Candidate staging table: ``dwd_commerce_wap.fct_order_settlement_staging``
- Public consumer view: ``pub_commerce.fct_order_settlement``
- Pointer table: ``pub_commerce.publish_pointer`` (``object_name``, ``generation``,
  ``relation_name``, ``previous_relation_name``)
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional

from ..engine import EngineConnection
from .models import MiniDataformExecutionError

WAP_STAGING_SCHEMA = "dwd_commerce_wap"
WAP_PUBLIC_SCHEMA = "pub_commerce"
WAP_DEFAULT_OBJECT_NAME = "fct_order_settlement"
WAP_DEFAULT_CANDIDATE_TABLE = f"{WAP_STAGING_SCHEMA}.{WAP_DEFAULT_OBJECT_NAME}_staging"
WAP_DEFAULT_PUBLIC_VIEW = f"{WAP_PUBLIC_SCHEMA}.{WAP_DEFAULT_OBJECT_NAME}"
WAP_POINTER_TABLE = f"{WAP_PUBLIC_SCHEMA}.publish_pointer"


@dataclass(frozen=True)
class WapPointerState:
    """Snapshot of one row in pub_commerce.publish_pointer."""

    object_name: str
    generation: int
    relation_name: str
    previous_relation_name: Optional[str]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "object_name": self.object_name,
            "generation": self.generation,
            "relation_name": self.relation_name,
            "previous_relation_name": self.previous_relation_name,
        }


@dataclass(frozen=True)
class WapPublishResult:
    """Outcome of a WAP publish or pointer-rollback operation."""

    published: bool
    action: str
    object_name: str
    generation: int
    relation_name: Optional[str]
    previous_relation_name: Optional[str]
    public_view: str
    candidate_relation: str
    reason_code: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "published": self.published,
            "action": self.action,
            "object_name": self.object_name,
            "generation": self.generation,
            "relation_name": self.relation_name,
            "previous_relation_name": self.previous_relation_name,
            "public_view": self.public_view,
            "candidate_relation": self.candidate_relation,
            "reason_code": self.reason_code,
        }


class WapPublishManager:
    """Manages atomic DuckDB WAP candidate publication and publish-pointer rollback."""

    def __init__(self, conn: EngineConnection) -> None:
        caps = conn.capabilities
        if caps.engine_mode != "native" or not caps.supports_schemas:
            raise MiniDataformExecutionError(
                f"WAP publish manager requires native DuckDB multi-schema capability ({caps.engine_label})",
                reason_code="UNSUPPORTED_COMPAT_ENGINE",
            )
        self.conn = conn
        self.ensure_initialized()

    def ensure_initialized(self) -> None:
        self.conn.execute(f"CREATE SCHEMA IF NOT EXISTS {WAP_STAGING_SCHEMA}")
        self.conn.execute(f"CREATE SCHEMA IF NOT EXISTS {WAP_PUBLIC_SCHEMA}")
        self.conn.execute(
            f"""
            CREATE TABLE IF NOT EXISTS {WAP_POINTER_TABLE} (
                object_name VARCHAR PRIMARY KEY,
                generation BIGINT,
                relation_name VARCHAR,
                previous_relation_name VARCHAR
            )
            """
        )

    def get_pointer(self, object_name: str = WAP_DEFAULT_OBJECT_NAME) -> Optional[WapPointerState]:
        rows = self.conn.execute_dicts(
            f"SELECT object_name, generation, relation_name, previous_relation_name "
            f"FROM {WAP_POINTER_TABLE} WHERE object_name = ?",
            (object_name,),
        )
        if not rows:
            return None
        r = rows[0]
        return WapPointerState(
            object_name=str(r["object_name"]),
            generation=int(r["generation"]),
            relation_name=str(r["relation_name"]),
            previous_relation_name=(
                str(r["previous_relation_name"]) if r["previous_relation_name"] is not None else None
            ),
        )

    def publish_candidate(
        self,
        *,
        assertion_passed: bool,
        object_name: str = WAP_DEFAULT_OBJECT_NAME,
        candidate_relation: str = WAP_DEFAULT_CANDIDATE_TABLE,
        public_view: str = WAP_DEFAULT_PUBLIC_VIEW,
    ) -> WapPublishResult:
        """Atomically publish candidate_relation if assertions passed; otherwise abort before transaction."""
        current = self.get_pointer(object_name)

        if not assertion_passed:
            return WapPublishResult(
                published=False,
                action="ABORTED_ASSERTION_FAILED",
                object_name=object_name,
                generation=current.generation if current is not None else 0,
                relation_name=current.relation_name if current is not None else None,
                previous_relation_name=(
                    current.previous_relation_name if current is not None else None
                ),
                public_view=public_view,
                candidate_relation=candidate_relation,
                reason_code="WAP_AUDIT_FAILED",
            )

        new_gen = (current.generation + 1) if current is not None else 1
        prev_rel = current.relation_name if current is not None else None
        base_prefix = candidate_relation
        if base_prefix.endswith("_staging"):
            base_prefix = base_prefix[: -len("_staging")]
        published_rel = f"{base_prefix}_gen_{new_gen:04d}"

        self.conn.execute("BEGIN TRANSACTION")
        try:
            self.conn.execute(
                f"CREATE OR REPLACE TABLE {published_rel} AS SELECT * FROM {candidate_relation}"
            )
            if current is None:
                self.conn.execute(
                    f"INSERT INTO {WAP_POINTER_TABLE} VALUES (?, ?, ?, ?)",
                    (object_name, new_gen, published_rel, prev_rel),
                )
            else:
                self.conn.execute(
                    f"UPDATE {WAP_POINTER_TABLE} "
                    f"SET generation = ?, relation_name = ?, previous_relation_name = ? "
                    f"WHERE object_name = ?",
                    (new_gen, published_rel, prev_rel, object_name),
                )
            self.conn.execute(
                f"CREATE OR REPLACE VIEW {public_view} AS SELECT * FROM {published_rel}"
            )
            self.conn.execute("COMMIT")
        except Exception:
            try:
                self.conn.execute("ROLLBACK")
            except Exception:
                pass
            raise

        return WapPublishResult(
            published=True,
            action="PUBLISHED",
            object_name=object_name,
            generation=new_gen,
            relation_name=published_rel,
            previous_relation_name=prev_rel,
            public_view=public_view,
            candidate_relation=candidate_relation,
            reason_code="WAP_PUBLISHED",
        )

    def rollback_pointer(
        self,
        *,
        object_name: str = WAP_DEFAULT_OBJECT_NAME,
        public_view: str = WAP_DEFAULT_PUBLIC_VIEW,
        candidate_relation: str = WAP_DEFAULT_CANDIDATE_TABLE,
    ) -> WapPublishResult:
        """Atomically roll back publish_pointer and public_view to previous_relation_name."""
        current = self.get_pointer(object_name)
        if current is None or current.previous_relation_name is None:
            raise MiniDataformExecutionError(
                f"Cannot rollback WAP pointer for {object_name!r}: no previous_relation_name recorded",
                reason_code="WAP_NO_PREVIOUS_GENERATION",
            )

        new_gen = current.generation + 1
        target_rel = current.previous_relation_name
        prev_rel = current.relation_name

        self.conn.execute("BEGIN TRANSACTION")
        try:
            self.conn.execute(
                f"UPDATE {WAP_POINTER_TABLE} "
                f"SET generation = ?, relation_name = ?, previous_relation_name = ? "
                f"WHERE object_name = ?",
                (new_gen, target_rel, prev_rel, object_name),
            )
            self.conn.execute(
                f"CREATE OR REPLACE VIEW {public_view} AS SELECT * FROM {target_rel}"
            )
            self.conn.execute("COMMIT")
        except Exception:
            try:
                self.conn.execute("ROLLBACK")
            except Exception:
                pass
            raise

        return WapPublishResult(
            published=True,
            action="ROLLED_BACK",
            object_name=object_name,
            generation=new_gen,
            relation_name=target_rel,
            previous_relation_name=prev_rel,
            public_view=public_view,
            candidate_relation=candidate_relation,
            reason_code="WAP_POINTER_ROLLED_BACK",
        )
