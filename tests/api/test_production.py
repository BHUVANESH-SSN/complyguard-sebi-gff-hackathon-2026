"""Production readiness tests: auth, demo guards, security headers, audit verify, async jobs, LOCAL_ONLY."""
import datetime
import os
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.main import app
from app.db.database import Base, get_db
from app.db.models import AuditTrail, IngestionJob
from app.graph.build_graph import _allow_memory_fallback
from app.graph.nodes import compute_audit_hash, extractor_node
from app.services.audit_verifier import verify_audit_chain


def _make_sqlite_session_factory():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)


def test_security_headers_and_request_id():
    client = TestClient(app)
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.headers.get("X-Content-Type-Options") == "nosniff"
    assert resp.headers.get("X-Frame-Options") == "DENY"
    assert resp.headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"
    assert resp.headers.get("X-Request-ID")

    custom = client.get("/health", headers={"X-Request-ID": "trace-abc-123"})
    assert custom.headers.get("X-Request-ID") == "trace-abc-123"


def test_auth_enforced_in_production(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.delenv("AUTH_ENABLED", raising=False)
    monkeypatch.setenv("REGOPS_API_KEYS", "user-secret")
    monkeypatch.setenv("REGOPS_ADMIN_KEYS", "admin-secret")

    client = TestClient(app)

    # Missing key -> 401
    r_missing = client.post("/evidence", json={"obligation_id": "x", "description": "d"})
    assert r_missing.status_code == 401

    # Invalid key -> 403
    r_bad = client.post(
        "/evidence",
        headers={"X-API-Key": "wrong"},
        json={"obligation_id": "x", "description": "d"},
    )
    assert r_bad.status_code == 403

    # User key cannot hit admin route -> 403
    r_non_admin = client.post("/demo/reset", headers={"X-API-Key": "user-secret"})
    assert r_non_admin.status_code == 403

    # Even admin key is blocked from demo endpoints in production by default
    r_demo_prod = client.post("/demo/reset", headers={"X-API-Key": "admin-secret"})
    assert r_demo_prod.status_code == 403
    assert "disabled in production" in r_demo_prod.json()["detail"].lower()


def test_upload_rejects_non_pdf_and_spoofed_magic_bytes():
    client = TestClient(app)

    r_ext = client.post("/upload", files={"file": ("notes.txt", b"%PDF-1.4 hi", "text/plain")})
    assert r_ext.status_code == 400

    r_magic = client.post("/upload", files={"file": ("fake.pdf", b"not-a-pdf-at-all", "application/pdf")})
    assert r_magic.status_code == 400
    assert "valid PDF" in r_magic.json()["detail"]


def test_audit_chain_verify_detects_valid_and_tampered_rows():
    Session = _make_sqlite_session_factory()
    db = Session()
    try:
        t1 = datetime.datetime(2026, 1, 1, 10, 0, 0)
        a1 = {"event": "ingested"}
        h1 = compute_audit_hash("", a1, t1)

        t2 = datetime.datetime(2026, 1, 1, 10, 5, 0)
        a2 = {"event": "approved"}
        h2 = compute_audit_hash(h1, a2, t2)

        db.add(AuditTrail(id="e1", thread_id="t1", node_name="finalize", action=a1, actor="sys", timestamp=t1, prev_hash="", hash=h1))
        db.add(AuditTrail(id="e2", thread_id="t1", node_name="human_review", action=a2, actor="bob", timestamp=t2, prev_hash=h1, hash=h2))
        db.commit()

        assert verify_audit_chain(db)["valid"] is True

        # Tamper with action payload on e2
        row = db.query(AuditTrail).filter(AuditTrail.id == "e2").one()
        row.action = {"event": "forged"}
        db.commit()

        res = verify_audit_chain(db)
        assert res["valid"] is False
        assert res["broken_at_id"] == "e2"
    finally:
        db.close()


def test_upload_async_queues_and_tracks_job():
    Session = _make_sqlite_session_factory()

    def override():
        db = Session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override
    try:
        fake_graph = MagicMock()
        fake_graph.invoke.return_value = {
            "diff_status": "new",
            "task": {"id": "task-1", "obligation_id": "obl-1", "due_date": None},
        }
        with (
            patch("app.api.main.SessionLocal", Session),
            patch("app.api.main.extract_and_clean", return_value="1. Do X."),
            patch("app.api.main.build_graph", return_value=fake_graph),
            patch("app.api.main.mark_superseded_obligations", return_value=[]),
        ):
            client = TestClient(app)
            r = client.post(
                "/upload/async",
                files={"file": ("async_demo.pdf", b"%PDF-1.4 demo", "application/pdf")},
            )
            assert r.status_code == 202
            job_id = r.json()["job_id"]

            jr = client.get(f"/jobs/{job_id}")
            assert jr.status_code == 200
            body = jr.json()
            assert body["id"] == job_id
            assert body["status"] == "completed"
            assert body["total_clauses"] == 1
            assert body["processed_clauses"] == 1
    finally:
        app.dependency_overrides.clear()
        path = "data/raw_pdfs/async_demo.pdf"
        if os.path.exists(path):
            try:
                os.remove(path)
            except OSError:
                pass


def test_local_only_enforced_in_extractor_node(monkeypatch):
    monkeypatch.setenv("LOCAL_ONLY", "true")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)

    fake_json = (
        '{"requirement": "Keep daily logs", "frequency": "daily", '
        '"evidence_type": "CSV log", "deadline_rule": "daily", '
        '"deadline_confidence": 0.9, "entity_confidence": 0.9, '
        '"evidence_confidence": 0.9, "overall_confidence": 0.9}'
    )
    with patch("app.services.slm_analyzer.query_ollama", return_value=fake_json) as mock_ollama:
        res = extractor_node({"clause_id": "c-1", "raw_clause": "Brokers shall keep daily logs."})

    mock_ollama.assert_called_once()
    assert res["extracted_obligation"]["requirement"] == "Keep daily logs"


def test_production_disables_memory_checkpointer_fallback(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.delenv("ALLOW_MEMORY_CHECKPOINTER_FALLBACK", raising=False)
    assert _allow_memory_fallback() is False

    monkeypatch.setenv("ALLOW_MEMORY_CHECKPOINTER_FALLBACK", "true")
    assert _allow_memory_fallback() is True
