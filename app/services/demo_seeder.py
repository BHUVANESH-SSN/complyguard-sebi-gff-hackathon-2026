import datetime
import uuid
from sqlalchemy.orm import Session
from app.db.models import (
    Circular, Section, Clause, Obligation, Task, EvidenceLog, Evidence,
    AuditTrail, CompanyObligation, WorkflowStateRecord, GapResult,
    SOURCE_REGULATORY, SOURCE_COMPANY
)
from app.services.workflow_state import WorkflowState, set_state
from app.embeddings.embedder import embed_texts
from app.embeddings.qdrant_client import get_client, ensure_collection, upsert_chunks
from app.graph.nodes import compute_audit_hash

DEMO_CIRCULAR_ID = "SEBI/HO/MIRSD/DoP/CIR/P/2026/08"
DEMO_CIRCULAR_NAME = "SEBI Master Circular for Stock Brokers (Demo Edition)"

def reset_demo(db: Session):
    """Resets the demo by clearing all tables and putting the state back to IDLE."""
    db.query(EvidenceLog).delete()
    db.query(Evidence).delete()
    db.query(Task).delete()
    db.query(AuditTrail).delete()
    db.query(CompanyObligation).delete()
    db.query(GapResult).delete()
    db.query(Obligation).delete()
    db.query(Clause).delete()
    db.query(Section).delete()
    db.query(Circular).delete()
    db.query(WorkflowStateRecord).delete()
    db.commit()

    # Clear Qdrant collection if it exists
    try:
        client = get_client()
        client.delete_collection("circular_clauses")
    except Exception as e:
        print(f"[DEMO RESET] Qdrant delete failed: {e}")

    # Set state back to IDLE
    set_state(WorkflowState.IDLE, db)

def seed_demo_full(db: Session):
    """Wipes the database and seeds it with complete mock circular compliance details."""
    reset_demo(db)

    # 1. Circular
    circular = Circular(
        id=DEMO_CIRCULAR_ID,
        name=DEMO_CIRCULAR_NAME,
        ingested_at=datetime.datetime.now()
    )
    db.add(circular)
    db.flush()

    # 2. Section
    section = Section(
        id="sec-cybersecurity",
        circular_id=DEMO_CIRCULAR_ID,
        title="Chapter V - Cybersecurity & Operational Redundancy"
    )
    db.add(section)
    db.flush()

    # 3. Clauses & Chunks
    clause_texts = [
        "1.1. Stock Brokers operating core trading terminals must maintain a dual-redundant backup power generator at all core operations centers.",
        "2.1. Establish a cybersecurity incident response desk and document all unauthorized access attempts on a continuous basis.",
        "3.1. Concerted audits must be conducted quarterly for all system redundancy facilities to verify switchover capabilities."
    ]

    clauses = []
    for idx, text in enumerate(clause_texts):
        cl = Clause(
            id=f"clause-{idx+1}",
            section_id="sec-cybersecurity",
            text=text,
            page_number=1
        )
        db.add(cl)
        clauses.append(cl)
    db.flush()

    # 4. Obligations
    ob1 = Obligation(
        id="ob-power",
        clause_id="clause-1",
        requirement="Implement a dual-redundant backup power generator at all core operations centers.",
        frequency="daily",
        evidence_type="Generator logs & health reports",
        deadline_rule="Immediate",
        intermediary="stockbroker",
        status="active",
        source_type=SOURCE_REGULATORY
    )
    ob2 = Obligation(
        id="ob-cyber",
        clause_id="clause-2",
        requirement="Establish a cybersecurity incident response desk and document all unauthorized access attempts.",
        frequency="continuous",
        evidence_type="Incident response logs & SIEM reports",
        deadline_rule="Monthly",
        intermediary="stockbroker",
        status="active",
        source_type=SOURCE_REGULATORY
    )
    ob3 = Obligation(
        id="ob-audit",
        clause_id="clause-3",
        requirement="Concerted audits must be conducted quarterly for all system redundancy facilities.",
        frequency="quarterly",
        evidence_type="System redundancy audit signs",
        deadline_rule="Quarterly",
        intermediary="stockbroker",
        status="active",
        source_type=SOURCE_REGULATORY
    )
    db.add_all([ob1, ob2, ob3])
    db.flush()

    # 5. Tasks
    task1 = Task(
        id="task-power",
        obligation_id="ob-power",
        owner="infrastructure_ops",
        due_date=datetime.datetime.now() + datetime.timedelta(days=30),
        status="met"
    )
    task2 = Task(
        id="task-cyber",
        obligation_id="ob-cyber",
        owner="security_team",
        due_date=datetime.datetime.now() + datetime.timedelta(days=15),
        status="met"
    )
    task3 = Task(
        id="task-audit",
        obligation_id="ob-audit",
        owner="internal_auditor",
        due_date=datetime.datetime.now() - datetime.timedelta(days=10),
        status="open"  # Overdue!
    )
    db.add_all([task1, task2, task3])
    db.flush()

    # 6. Evidence logs
    ev1 = Evidence(
        id="ev-1",
        file_ref="dual_generator_health_log.csv",
        submitted_at=datetime.datetime.now() - datetime.timedelta(days=1),
        obligation_id="ob-power"
    )
    ev2 = Evidence(
        id="ev-2",
        file_ref="siem_incident_report_july.pdf",
        submitted_at=datetime.datetime.now() - datetime.timedelta(days=2),
        obligation_id="ob-cyber"
    )
    db.add_all([ev1, ev2])
    db.flush()

    # Evidence logs
    elog1 = EvidenceLog(
        id="elog-1",
        task_id="task-power",
        file_ref="dual_generator_health_log.csv",
        submitted_at=datetime.datetime.now() - datetime.timedelta(days=1)
    )
    elog2 = EvidenceLog(
        id="elog-2",
        task_id="task-cyber",
        file_ref="siem_incident_report_july.pdf",
        submitted_at=datetime.datetime.now() - datetime.timedelta(days=2)
    )
    db.add_all([elog1, elog2])
    db.flush()

    # 7. Audit logs
    # Hash chain entries
    a1_action = {"action": "Circular ingested", "circular_name": DEMO_CIRCULAR_NAME}
    a1_ts = datetime.datetime.now() - datetime.timedelta(days=3)
    a1_hash = compute_audit_hash("", a1_action, a1_ts)
    audit1 = AuditTrail(
        id=str(uuid.uuid4()),
        thread_id=DEMO_CIRCULAR_ID,
        node_name="Circular ingested",
        action=a1_action,
        actor="system",
        timestamp=a1_ts,
        prev_hash="",
        hash=a1_hash
    )

    a2_action = {"action": "Obligations extracted", "count": 3}
    a2_ts = datetime.datetime.now() - datetime.timedelta(days=2)
    a2_hash = compute_audit_hash(a1_hash, a2_action, a2_ts)
    audit2 = AuditTrail(
        id=str(uuid.uuid4()),
        thread_id=DEMO_CIRCULAR_ID,
        node_name="Obligations extracted",
        action=a2_action,
        actor="system",
        timestamp=a2_ts,
        prev_hash=a1_hash,
        hash=a2_hash
    )
    
    a3_action = {"action": "Gap check run", "compliance_score": 66}
    a3_ts = datetime.datetime.now() - datetime.timedelta(days=1)
    a3_hash = compute_audit_hash(a2_hash, a3_action, a3_ts)
    audit3 = AuditTrail(
        id=str(uuid.uuid4()),
        thread_id=DEMO_CIRCULAR_ID,
        node_name="Gap check run",
        action=a3_action,
        actor="system",
        timestamp=a3_ts,
        prev_hash=a2_hash,
        hash=a3_hash
    )
    db.add_all([audit1, audit2, audit3])
    db.flush()

    # 8. Company Obligations
    co1 = CompanyObligation(
        id="co-1",
        requirement="Implement a dual-redundant backup power generator at all core operations centers.",
        frequency="daily",
        evidence_type="Generator logs & health reports",
        deadline_rule="Immediate",
        owner="infrastructure_ops",
        due_date=datetime.datetime.now() + datetime.timedelta(days=30),
        status="active",
        source_type=SOURCE_COMPANY
    )
    co2 = CompanyObligation(
        id="co-2",
        requirement="Establish a cybersecurity incident response desk and document all unauthorized access attempts.",
        frequency="continuous",
        evidence_type="Incident response logs & SIEM reports",
        deadline_rule="Monthly",
        owner="security_team",
        due_date=datetime.datetime.now() + datetime.timedelta(days=15),
        status="active",
        source_type=SOURCE_COMPANY
    )
    co3 = CompanyObligation(
        id="co-3",
        requirement="Concerted audits must be conducted half-yearly for all system redundancy facilities.",  # Frequency gap!
        frequency="half-yearly",
        evidence_type="System redundancy audit signs",
        deadline_rule="Quarterly",
        owner="internal_auditor",
        due_date=datetime.datetime.now() - datetime.timedelta(days=10),
        status="active",
        source_type=SOURCE_COMPANY
    )
    db.add_all([co1, co2, co3])
    db.flush()

    # 9. Gap Results
    gap_res = GapResult(
        id=DEMO_CIRCULAR_ID,
        regulatory_count=3,
        company_count=3,
        compliance_score=66,
        missing=[],
        extra=[],
        met=[
            {"regulatory_id": "ob-power", "company_id": "co-1", "similarity": 1.0},
            {"regulatory_id": "ob-cyber", "company_id": "co-2", "similarity": 1.0}
        ],
        overdue=[
            {"regulatory_id": "ob-audit", "company_id": "co-3", "similarity": 0.82}
        ],
        calculated_at=datetime.datetime.now()
    )
    db.add(gap_res)
    db.flush()

    # 10. Seed Qdrant collection for RAG Copilot Chat
    try:
        client = get_client()
        ensure_collection(client, "circular_clauses", vector_size=768)

        # Generate vectors locally
        vectors = embed_texts(clause_texts)
        metadatas = [
            {"circular_id": DEMO_CIRCULAR_ID, "clause_id": cl.id, "obligation_id": ob.id}
            for cl, ob in zip(clauses, [ob1, ob2, ob3])
        ]
        upsert_chunks(client, clause_texts, vectors, metadatas)
    except Exception as e:
        print(f"[DEMO SEED] Qdrant upsert failed: {e}")

    # Set state to DASHBOARD_READY
    set_state(WorkflowState.DASHBOARD_READY, db)
    db.commit()
