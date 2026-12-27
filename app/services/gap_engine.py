"""
gap_engine.py (V3)

Compares regulatory obligations (extracted from SEBI circulars) against company
obligations (imported from CSV) to produce structured, attribute-aware gap results.

V3 upgrades:
- Semantic cosine similarity matching via sentence embeddings (with deterministic
  SequenceMatcher fallback when embedding models are unavailable or disabled).
- Attribute mismatch detection across frequency, evidence_type, and deadline_rule
  (surfaces `modified` gaps instead of falsely marking them covered).
- Clear separation between `met`, `pending`, `overdue`, `modified`, `missing`, `extra`.
- Persists snapshot rows into the `gap_results` table.
"""
import difflib
import os
import uuid
from datetime import date, datetime, timezone
from fastapi import HTTPException


def compute_status(has_evidence: bool, deadline: str | None, today: date) -> str:
    if has_evidence:
        return "met"
    if deadline and date.fromisoformat(deadline) < today:
        return "overdue"
    return "pending"


def update_all_task_statuses(db) -> None:
    """Recompute status for every Task, based on its EvidenceLog rows and due_date."""
    from app.db.models import EvidenceLog, Task

    today = date.today()
    for task in db.query(Task).all():
        if task.status == "met":
            continue
        has_evidence = (
            db.query(EvidenceLog).filter(EvidenceLog.task_id == task.id).first()
            is not None
        )
        deadline = task.due_date.date().isoformat() if task.due_date else None
        task.status = compute_status(has_evidence, deadline, today)
    db.commit()


def get_gaps(db) -> list:
    """Legacy shim: still returns overdue/pending Tasks for backwards-compat."""
    from app.db.models import Task

    update_all_task_statuses(db)
    return db.query(Task).filter(Task.status.in_(["pending", "overdue"])).all()


def has_company_obligations(db) -> bool:
    """Return True if at least one CompanyObligation row exists."""
    from app.db.models import CompanyObligation
    return db.query(CompanyObligation).first() is not None


def _norm_attr(value: str | None) -> str:
    return " ".join((value or "").strip().lower().split())


def detect_attribute_mismatches(reg, co) -> list[dict]:
    """Compare structured compliance fields between matched regulatory & company rows."""
    mismatches = []
    reg_freq, co_freq = _norm_attr(reg.frequency), _norm_attr(co.frequency)
    if reg_freq and co_freq and reg_freq != co_freq:
        mismatches.append({
            "field": "frequency",
            "regulatory": reg.frequency,
            "company": co.frequency,
        })

    reg_ev, co_ev = _norm_attr(reg.evidence_type), _norm_attr(co.evidence_type)
    if reg_ev and co_ev:
        ev_sim = difflib.SequenceMatcher(None, reg_ev, co_ev).ratio()
        if ev_sim < 0.65:
            mismatches.append({
                "field": "evidence_type",
                "regulatory": reg.evidence_type,
                "company": co.evidence_type,
            })

    reg_dl, co_dl = _norm_attr(reg.deadline_rule), _norm_attr(co.deadline_rule)
    if reg_dl and co_dl and reg_dl != co_dl and reg_dl != "immediate":
        mismatches.append({
            "field": "deadline_rule",
            "regulatory": reg.deadline_rule,
            "company": co.deadline_rule,
        })

    return mismatches


def _compute_similarity_matrix(reg_texts: list[str], co_texts: list[str]) -> tuple[list[list[float]], str]:
    """Compute pairwise similarity matrix using embeddings if available, else SequenceMatcher."""
    use_embeddings = os.environ.get("GAP_USE_EMBEDDINGS", "true").lower() == "true"
    if use_embeddings and reg_texts and co_texts:
        try:
            import numpy as np
            from app.embeddings.embedder import embed_texts

            reg_vecs = np.array(embed_texts(reg_texts), dtype=float)
            co_vecs = np.array(embed_texts(co_texts), dtype=float)
            reg_norms = np.linalg.norm(reg_vecs, axis=1, keepdims=True) + 1e-9
            co_norms = np.linalg.norm(co_vecs, axis=1, keepdims=True) + 1e-9
            sim = (reg_vecs / reg_norms) @ (co_vecs / co_norms).T
            return sim.tolist(), "semantic_embeddings"
        except Exception:
            pass

    matrix = []
    for r in reg_texts:
        rl = (r or "").lower()
        row = [difflib.SequenceMatcher(None, rl, (c or "").lower()).ratio() for c in co_texts]
        matrix.append(row)
    return matrix, "lexical_sequence_matcher"


def run_gap_analysis(db, use_embeddings: bool | None = None) -> dict:
    """
    Full V3 gap analysis comparing regulatory obligations against company obligations.

    Raises HTTP 400 if no company obligations exist.
    """
    from app.db.models import Obligation, CompanyObligation, GapResult, SOURCE_REGULATORY

    if not has_company_obligations(db):
        raise HTTPException(
            status_code=400,
            detail="Company obligations have not been uploaded. Please import your company obligations CSV before running gap analysis."
        )

    regulatory = db.query(Obligation).filter(
        Obligation.status == "active",
        Obligation.source_type == SOURCE_REGULATORY
    ).all()

    company = db.query(CompanyObligation).filter(
        CompanyObligation.status.in_(["open", "met"])
    ).all()

    if not regulatory:
        return {
            "regulatory_count": 0,
            "company_count": len(company),
            "missing": [],
            "modified": [],
            "extra": [_co_to_dict(c) for c in company],
            "met": [],
            "pending": [],
            "overdue": [],
            "matching_method": "none",
            "compliance_score": 0.0,
        }

    reg_texts = [r.requirement or "" for r in regulatory]
    co_texts = [c.requirement or "" for c in company]

    if use_embeddings is False:
        matrix = [
            [difflib.SequenceMatcher(None, rl.lower(), cl.lower()).ratio() for cl in co_texts]
            for rl in reg_texts
        ]
        matching_method = "lexical_sequence_matcher"
    else:
        matrix, matching_method = _compute_similarity_matrix(reg_texts, co_texts)

    # Higher threshold for dense cosine similarity (bge scores unrelated pairs ~0.4-0.6)
    THRESHOLD = 0.72 if matching_method == "semantic_embeddings" else 0.70
    today = date.today()

    matched_reg_ids = set()
    matched_co_ids = set()
    met_items = []
    pending_items = []
    overdue_items = []
    modified_items = []
    gap_rows = []
    now = datetime.now(timezone.utc).replace(tzinfo=None)

    for i, reg in enumerate(regulatory):
        best_score = 0.0
        best_co = None
        for j, co in enumerate(company):
            score = matrix[i][j]
            if score > best_score:
                best_score = score
                best_co = co

        if best_co and best_score >= THRESHOLD:
            matched_reg_ids.add(reg.id)
            matched_co_ids.add(best_co.id)
            mismatches = detect_attribute_mismatches(reg, best_co)
            is_met = best_co.status == "met"
            is_overdue = (
                not is_met
                and best_co.due_date
                and best_co.due_date.date() < today
            )

            item = {
                "regulatory_id": reg.id,
                "company_id": best_co.id,
                "requirement": reg.requirement,
                "company_requirement": best_co.requirement,
                "regulatory_frequency": reg.frequency,
                "company_frequency": best_co.frequency,
                "match_score": round(best_score * 100),
                "due_date": best_co.due_date.date().isoformat() if best_co.due_date else None,
                "mismatches": mismatches,
            }

            if mismatches:
                item["status"] = "modified"
                modified_items.append(item)
                gap_type = "modified"
                detail = "; ".join(
                    f"{m['field']}: regulatory='{m['regulatory']}' vs company='{m['company']}'"
                    for m in mismatches
                )
            elif is_met:
                item["status"] = "met"
                met_items.append(item)
                gap_type = "met"
                detail = f"Matched ({item['match_score']}%) and fulfilled"
            elif is_overdue:
                item["status"] = "overdue"
                overdue_items.append(item)
                gap_type = "overdue"
                detail = f"Matched ({item['match_score']}%) but past due ({item['due_date']})"
            else:
                item["status"] = "pending"
                pending_items.append(item)
                gap_type = "pending"
                detail = f"Matched ({item['match_score']}%) and in progress"

            gap_rows.append(GapResult(
                id=str(uuid.uuid4()),
                regulatory_obligation_id=reg.id,
                company_obligation_id=best_co.id,
                gap_type=gap_type,
                detail=detail,
                computed_at=now,
            ))

    missing = []
    for r in regulatory:
        if r.id not in matched_reg_ids:
            missing.append({
                "regulatory_id": r.id,
                "requirement": r.requirement,
                "frequency": r.frequency,
                "evidence_type": r.evidence_type,
            })
            gap_rows.append(GapResult(
                id=str(uuid.uuid4()),
                regulatory_obligation_id=r.id,
                company_obligation_id=None,
                gap_type="missing",
                detail="No matching company obligation found",
                computed_at=now,
            ))

    extra = []
    for c in company:
        if c.id not in matched_co_ids:
            extra.append(_co_to_dict(c))
            gap_rows.append(GapResult(
                id=str(uuid.uuid4()),
                regulatory_obligation_id=None,
                company_obligation_id=c.id,
                gap_type="extra",
                detail="Company obligation has no corresponding regulatory requirement",
                computed_at=now,
            ))

    # Persist latest gap snapshot to gap_results table
    try:
        db.query(GapResult).delete()
        db.add_all(gap_rows)
        db.commit()
    except Exception:
        db.rollback()

    total = len(regulatory)
    # Full credit for met; half credit for pending (in-progress, no mismatches)
    weighted_fulfilled = len(met_items) + 0.5 * len(pending_items)
    compliance_score = round((weighted_fulfilled / total) * 100, 1) if total > 0 else 0.0

    return {
        "regulatory_count": len(regulatory),
        "company_count": len(company),
        "missing": missing,
        "modified": modified_items,
        "extra": extra,
        "met": met_items,
        "pending": pending_items,
        "overdue": overdue_items,
        "matching_method": matching_method,
        "compliance_score": compliance_score,
    }


def _co_to_dict(co) -> dict:
    return {
        "company_id": co.id,
        "requirement": co.requirement,
        "frequency": co.frequency,
        "due_date": co.due_date.date().isoformat() if co.due_date else None,
        "status": co.status,
    }
