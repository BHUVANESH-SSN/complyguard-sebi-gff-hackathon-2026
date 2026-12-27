"""Detects obligations superseded by a newer circular version.

This is a batch-level concern ("does any active regulatory obligation have no match
anywhere in the new circular?"), not a per-clause one, so it's a plain function a
driver script calls after all of a circular's clauses have been run through the graph
— not a LangGraph node.
"""
from app.db.models import Obligation, SOURCE_REGULATORY


def mark_superseded_obligations(
    db,
    circular_id: str,
    matched_obligation_ids: set[str],
    target_circular_id: str | None = None,
) -> list[str]:
    """Mark unmatched active *regulatory* obligations as superseded.

    Company-imported obligations (source_type='company') are never touched.
    When ``target_circular_id`` is provided, only obligations originating from
    that prior circular are eligible for supersession.
    """
    query = db.query(Obligation).filter(
        Obligation.status == "active",
        Obligation.source_type == SOURCE_REGULATORY,
    )
    if target_circular_id is not None:
        query = query.filter(Obligation.origin_circular_id == target_circular_id)

    superseded_ids = []
    for obligation in query.all():
        if obligation.id not in matched_obligation_ids:
            obligation.status = "superseded"
            superseded_ids.append(obligation.id)
    db.commit()
    return superseded_ids
