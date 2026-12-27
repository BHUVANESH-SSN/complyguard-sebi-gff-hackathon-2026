"""Cryptographic integrity verifier for the SHA-256 hash-chained AuditTrail."""
from app.db.models import AuditTrail
from app.graph.nodes import compute_audit_hash


def verify_audit_chain(db) -> dict:
    """Walk all AuditTrail rows in chronological order and verify every link and digest."""
    rows = db.query(AuditTrail).order_by(AuditTrail.timestamp.asc(), AuditTrail.id.asc()).all()
    expected_prev = ""

    for idx, row in enumerate(rows):
        if row.prev_hash is None or row.hash is None:
            return {
                "valid": False,
                "checked_entries": idx + 1,
                "total_entries": len(rows),
                "broken_at_id": row.id,
                "reason": "Missing prev_hash or hash field.",
            }

        if row.prev_hash != expected_prev:
            return {
                "valid": False,
                "checked_entries": idx + 1,
                "total_entries": len(rows),
                "broken_at_id": row.id,
                "reason": "Chain link mismatch (prev_hash does not match prior entry hash).",
            }

        recomputed = compute_audit_hash(row.prev_hash, row.action or {}, row.timestamp)
        if row.hash != recomputed:
            return {
                "valid": False,
                "checked_entries": idx + 1,
                "total_entries": len(rows),
                "broken_at_id": row.id,
                "reason": "Hash digest mismatch (row contents or timestamp appear modified).",
            }

        expected_prev = row.hash

    return {
        "valid": True,
        "checked_entries": len(rows),
        "total_entries": len(rows),
        "broken_at_id": None,
        "reason": None,
    }
