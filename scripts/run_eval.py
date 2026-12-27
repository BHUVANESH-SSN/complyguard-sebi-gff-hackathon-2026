"""Offline evaluation harness for RegOps AI V3.

Measures:
1. Pydantic validation & confidence-gate accuracy on golden clause payloads.
2. Gap Engine v3 classification accuracy (met, pending, overdue, modified, missing).
3. XSS neutralization check on generate_text_diff().

Usage:
    python -m scripts.run_eval
    python -m scripts.run_eval --use-embeddings
"""
import argparse
import datetime
import json
import sys
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db.database import Base
from app.db.models import CompanyObligation, Obligation, SOURCE_REGULATORY
from app.graph.nodes import generate_text_diff, validation_node
from app.services.gap_engine import run_gap_analysis


def load_golden(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def eval_validation(cases: list[dict]) -> dict:
    correct = 0
    details = []
    for case in cases:
        res = validation_node({"clause_id": case["id"], "extracted_obligation": case["payload"], "extraction_retries": 0})
        actual = res["validation_status"]
        ok = actual == case["expected_status"]
        correct += int(ok)
        details.append({"id": case["id"], "expected": case["expected_status"], "actual": actual, "ok": ok})
    total = len(cases)
    return {"passed": correct, "total": total, "accuracy": round(correct / total * 100, 1) if total else 0.0, "details": details}


def eval_gap_engine(cases: list[dict], use_embeddings: bool) -> dict:
    correct = 0
    details = []
    for case in cases:
        engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(engine)
        db = sessionmaker(bind=engine)()
        try:
            reg = case["regulatory"]
            db.add(Obligation(
                id=reg["id"],
                clause_id=f"cl-{reg['id']}",
                requirement=reg["requirement"],
                frequency=reg["frequency"],
                evidence_type=reg["evidence_type"],
                deadline_rule=reg["deadline_rule"],
                status="active",
                source_type=SOURCE_REGULATORY,
            ))
            co = case["company"]
            if co is not None:
                due_dt = datetime.datetime.fromisoformat(co["due_date"]) if co.get("due_date") else None
                db.add(CompanyObligation(
                    id=co["id"],
                    requirement=co["requirement"],
                    frequency=co["frequency"],
                    evidence_type=co["evidence_type"],
                    deadline_rule=co["deadline_rule"],
                    status=co["status"],
                    due_date=due_dt,
                ))
            else:
                # Gap analysis requires >=1 company row; add an unrelated dummy row
                db.add(CompanyObligation(
                    id="co-unrelated",
                    requirement="Employee canteen hygiene inspection checklist for headquarters.",
                    frequency="monthly",
                    evidence_type="Health inspection log",
                    deadline_rule="monthly",
                    status="met",
                ))
            db.commit()

            report = run_gap_analysis(db, use_embeddings=use_embeddings)
            actual = "unknown"
            for bucket in ("met", "pending", "overdue", "modified", "missing"):
                if any(item.get("regulatory_id") == reg["id"] for item in report.get(bucket, [])):
                    actual = bucket
                    break

            ok = actual == case["expected_bucket"]
            correct += int(ok)
            details.append({"id": case["id"], "expected": case["expected_bucket"], "actual": actual, "ok": ok})
        finally:
            db.close()

    total = len(cases)
    return {"passed": correct, "total": total, "accuracy": round(correct / total * 100, 1) if total else 0.0, "details": details}


def eval_xss(cases: list[dict]) -> dict:
    correct = 0
    details = []
    for case in cases:
        diff_html = generate_text_diff(case["old_text"], case["new_text"])
        leaked = ("<script>" in diff_html.lower()) or ("<img " in diff_html.lower())
        ok = not leaked
        correct += int(ok)
        details.append({"id": case["id"], "ok": ok, "escaped_sample": diff_html})
    total = len(cases)
    return {"passed": correct, "total": total, "accuracy": round(correct / total * 100, 1) if total else 0.0, "details": details}


def main():
    parser = argparse.ArgumentParser(description="Run RegOps AI V3 evaluation benchmark.")
    parser.add_argument("--dataset", default="eval/golden_clauses.json")
    parser.add_argument("--use-embeddings", action="store_true")
    args = parser.parse_args()

    data = load_golden(Path(args.dataset))
    val = eval_validation(data["validation_cases"])
    gap = eval_gap_engine(data["gap_cases"], use_embeddings=args.use_embeddings)
    xss = eval_xss(data["security_cases"])

    print("\n=== RegOps AI V3 Evaluation Report ===")
    print(f"Validation Gate : {val['passed']}/{val['total']} ({val['accuracy']}%)")
    print(f"Gap Engine v3   : {gap['passed']}/{gap['total']} ({gap['accuracy']}%)")
    print(f"Diff XSS Safety : {xss['passed']}/{xss['total']} ({xss['accuracy']}%)")

    all_ok = (val["passed"] == val["total"]) and (gap["passed"] == gap["total"]) and (xss["passed"] == xss["total"])
    if not all_ok:
        print("\nFailures:")
        for section, res in (("validation", val), ("gap_engine", gap), ("xss", xss)):
            for d in res["details"]:
                if not d["ok"]:
                    print(f"  [{section}] {d}")
        sys.exit(1)

    print("\nAll evaluation checks passed.")


if __name__ == "__main__":
    main()
