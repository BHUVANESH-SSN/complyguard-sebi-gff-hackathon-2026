"""Human-review API routes: resume a paused compliance-pipeline run with a decision."""
import json
from fastapi import APIRouter, HTTPException, Depends, BackgroundTasks
from pydantic import BaseModel
from sqlalchemy.orm import Session
from langgraph.types import Command

from app.api.auth import require_api_key
from app.db.database import get_db
from app.db.models import ReviewQueue
from app.graph.build_graph import build_graph

router = APIRouter()

_graph = None


def _get_graph():
    global _graph
    if _graph is None:
        _graph = build_graph()
    return _graph


def async_resume_graph(thread_id: str, action: str, obligation_data: dict = None):
    from app.db.database import SessionLocal
    try:
        graph = build_graph()
        config = {"configurable": {"thread_id": thread_id}}

        if action == "approve":
            decision = "approve"
        elif action == "reject":
            decision = "reject"
        elif action in ("edit", "amend"):
            decision = f"amend:{json.dumps(obligation_data or {})}"
        else:
            decision = "approve"

        graph.invoke(
            Command(resume={"decision": decision, "actor": "reviewer"}),
            config=config,
        )

        db = SessionLocal()
        try:
            item = db.query(ReviewQueue).filter(ReviewQueue.id == thread_id).first()
            if item:
                item.status = (
                    "approved" if action == "approve"
                    else ("rejected" if action == "reject" else "edited")
                )
                if obligation_data:
                    item.extracted_obligation = obligation_data
                db.commit()
        finally:
            db.close()
    except Exception as e:
        print(f"[ERROR] Asynchronous resume failed for thread {thread_id}: {e}")
        db = SessionLocal()
        try:
            item = db.query(ReviewQueue).filter(ReviewQueue.id == thread_id).first()
            if item:
                item.status = "resume_failed"
                item.llm_explanation = f"Resume failed: {e}"
                db.commit()
        except Exception:
            pass
        finally:
            db.close()


@router.get("/review/queue")
def get_review_queue(db: Session = Depends(get_db)):
    items = db.query(ReviewQueue).filter(ReviewQueue.status == "pending").all()
    results = []
    for item in items:
        results.append({
            "id": item.id,
            "circular_id": item.circular_id,
            "clause_id": item.clause_id,
            "previous_clause": item.previous_clause,
            "new_clause": item.new_clause,
            "highlighted_diff": item.highlighted_diff,
            "llm_explanation": item.llm_explanation,
            "confidence": item.confidence,
            "extracted_obligation": item.extracted_obligation,
            "status": item.status
        })
    return results


class ReviewActionPayload(BaseModel):
    action: str  # "approve", "reject", "edit"
    obligation_data: dict = None


@router.post("/review/{thread_id}/submit", dependencies=[Depends(require_api_key)])
def submit_review_action(
    thread_id: str,
    payload: ReviewActionPayload,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db)
):
    graph = _get_graph()
    config = {"configurable": {"thread_id": thread_id}}

    is_paused = bool(graph.get_state(config).next)

    # Validate amended payload fields when an editor submits an obligation edit
    if payload.action in ("edit", "amend") and payload.obligation_data:
        required_keys = {"requirement", "frequency", "evidence_type"}
        if required_keys <= set(payload.obligation_data.keys()):
            from app.graph.nodes import ExtractedObligation
            try:
                candidate = {
                    "deadline_confidence": 1.0,
                    "entity_confidence": 1.0,
                    "evidence_confidence": 1.0,
                    "overall_confidence": 1.0,
                    **payload.obligation_data,
                }
                ExtractedObligation(**candidate)
            except Exception as exc:
                raise HTTPException(
                    status_code=422,
                    detail=f"Invalid obligation amendment: {exc}",
                ) from exc

    # Try updating ReviewQueue table status if item exists
    item = None
    try:
        item = db.query(ReviewQueue).filter(ReviewQueue.id == thread_id).first()
        if item:
            if is_paused:
                # Mark as resuming; async_resume_graph writes final status on completion
                item.status = "resuming"
            else:
                item.status = (
                    "approved" if payload.action == "approve"
                    else ("rejected" if payload.action == "reject" else "edited")
                )
            if payload.obligation_data:
                item.extracted_obligation = payload.obligation_data
            db.commit()
    except Exception:
        pass

    if is_paused:
        # Run graph invoke in background task
        background_tasks.add_task(async_resume_graph, thread_id, payload.action, payload.obligation_data)
        return {"status": "resumed_async"}

    if item:
        return {"status": "updated_db_only"}

    raise HTTPException(
        status_code=409,
        detail=f"No pending review for thread '{thread_id}' — nothing is paused.",
    )


@router.post("/review/{thread_id}/decision", dependencies=[Depends(require_api_key)])
def submit_decision(
    thread_id: str,
    decision: str,
    actor: str = "reviewer",
    db: Session = Depends(get_db)
):
    graph = _get_graph()
    config = {"configurable": {"thread_id": thread_id}}

    is_paused = bool(graph.get_state(config).next)

    if is_paused:
        try:
            item = db.query(ReviewQueue).filter(ReviewQueue.id == thread_id).first()
            if item:
                item.status = "approved" if decision.startswith("approve") else ("rejected" if decision.startswith("reject") else "edited")
                db.commit()
        except Exception:
            pass

        from langgraph.errors import GraphInterrupt
        try:
            result = graph.invoke(
                Command(resume={"decision": decision, "actor": actor}),
                config=config,
            )
        except GraphInterrupt as exc:
            state_val = graph.get_state(config).values
            return {"status": "resumed_pending", "state": state_val}
            
        return {"status": "resumed", "state": result}

    item = None
    try:
        item = db.query(ReviewQueue).filter(ReviewQueue.id == thread_id).first()
        if item:
            item.status = "approved" if decision.startswith("approve") else ("rejected" if decision.startswith("reject") else "edited")
            db.commit()
            return {"status": "updated_db_only"}
    except Exception:
        pass

    raise HTTPException(
        status_code=409,
        detail=f"No pending review for thread '{thread_id}' — nothing is paused.",
    )
