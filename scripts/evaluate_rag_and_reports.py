"""Experimental RAG Retrieval & Multi-Agent Report Evaluation Benchmark.

Executes real measurements (Precision@K, Recall@K, MRR, Citation Correctness,
Retrieval Latency, Report Numerical Consistency, Citation Coverage, Completeness,
and Report Generation Latency) and outputs exact experimental results.
"""

from __future__ import annotations

import json
from pathlib import Path
import sys
import time
from typing import Any

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select

from app.agents.workflow import execute_multi_agent_report
from app.core.database import Base, SessionLocal, engine
import app.models  # noqa: F401
from app.models import AIReportCitation, AIReportSection, City, ForecastRun, ForecastValue
from app.rag.ingestion import seed_default_knowledge_base
from app.rag.vectorstore import get_knowledge_store


def evaluate_rag(k: int = 3) -> dict[str, Any]:
    eval_file = Path(__file__).resolve().parents[1] / "data" / "evaluation" / "rag_eval_dataset.json"
    dataset = json.loads(eval_file.read_text(encoding="utf-8"))
    store = get_knowledge_store()

    precisions: list[float] = []
    recalls: list[float] = []
    rrs: list[float] = []
    citation_correct = 0
    term_grounded = 0
    latencies_ms: list[float] = []
    per_question: list[dict[str, Any]] = []

    for item in dataset:
        t0 = time.perf_counter()
        hits = store.hybrid_search(
            item["question"],
            top_k=k,
            category=item.get("category"),
            jurisdiction=item.get("jurisdiction"),
        )
        lat_ms = (time.perf_counter() - t0) * 1000.0
        latencies_ms.append(lat_ms)

        expected_titles = [kw.lower() for kw in item["expected_doc_keywords"]]
        relevant_flags: list[bool] = []
        for h in hits:
            title_l = h["document_title"].lower()
            is_rel = any(kw in title_l for kw in expected_titles)
            relevant_flags.append(is_rel)

        rel_count = sum(1 for r in relevant_flags if r)
        p_at_k = rel_count / max(1, len(hits))
        r_at_k = 1.0 if rel_count > 0 else 0.0
        first_rank = next((idx + 1 for idx, r in enumerate(relevant_flags) if r), None)
        rr = (1.0 / first_rank) if first_rank else 0.0

        precisions.append(p_at_k)
        recalls.append(r_at_k)
        rrs.append(rr)
        if first_rank is not None:
            citation_correct += 1

        combined_text = " ".join(h["text"].lower() for h in hits)
        terms_hit = sum(1 for t in item["expected_answer_terms"] if t.lower() in combined_text)
        term_ratio = terms_hit / max(1, len(item["expected_answer_terms"]))
        if term_ratio >= 0.75:
            term_grounded += 1

        per_question.append(
            {
                "id": item["id"],
                "precision_at_k": round(p_at_k, 3),
                "recall_at_k": round(r_at_k, 3),
                "reciprocal_rank": round(rr, 3),
                "term_grounding_ratio": round(term_ratio, 3),
                "latency_ms": round(lat_ms, 2),
                "top_doc": hits[0]["document_title"] if hits else None,
            }
        )

    n = len(dataset)
    return {
        "k": k,
        "dataset_size": n,
        "precision_at_k": round(sum(precisions) / n, 4),
        "recall_at_k": round(sum(recalls) / n, 4),
        "mrr": round(sum(rrs) / n, 4),
        "citation_correctness_rate": round(citation_correct / n, 4),
        "evidence_grounding_rate": round(term_grounded / n, 4),
        "mean_retrieval_latency_ms": round(sum(latencies_ms) / n, 2),
        "per_question": per_question,
    }


def evaluate_report_generation(db) -> dict[str, Any]:
    city = db.scalar(select(City).where(City.name.ilike("%Delhi%")))
    if not city:
        return {"status": "skipped_no_city"}

    t0 = time.perf_counter()
    report = execute_multi_agent_report(
        db,
        city_id=city.id,
        report_type="comprehensive",
        pollutant="NO2",
        forecast_horizon_days=10,
    )
    gen_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    sections = list(db.scalars(select(AIReportSection).where(AIReportSection.report_id == report.id)).all())
    citations = list(db.scalars(select(AIReportCitation).where(AIReportCitation.report_id == report.id)).all())

    # Check numerical consistency against persisted ForecastValue rows
    latest_run = db.scalar(
        select(ForecastRun)
        .where(ForecastRun.city_id == city.id, ForecastRun.pollutant == "NO2")
        .order_by(ForecastRun.issued_at.desc())
        .limit(1)
    )
    sec_d = next((s for s in sections if s.section_code == "D"), None)
    numerical_consistent = False
    if latest_run and sec_d and sec_d.structured_data:
        db_vals = [
            round(v.predicted_concentration, 2)
            for v in db.scalars(
                select(ForecastValue).where(ForecastValue.run_id == latest_run.id).order_by(ForecastValue.horizon_days.asc())
            ).all()
        ]
        rep_vals = [d["predicted_concentration"] for d in (sec_d.structured_data.get("daily_forecasts") or [])]
        numerical_consistent = db_vals == rep_vals and len(db_vals) == 10

    completed_sections = sum(1 for s in sections if s.status == "completed")
    return {
        "report_id": report.id,
        "city": city.name,
        "total_sections": len(sections),
        "completed_sections": completed_sections,
        "completeness_ratio": round(completed_sections / 12.0, 4),
        "numerical_consistency_passed": numerical_consistent,
        "citation_count": len(citations),
        "citation_coverage_passed": len(citations) >= 3,
        "pdf_generated": bool(report.file_uri and Path(report.file_uri).exists()),
        "generation_latency_ms": gen_ms,
    }


def main() -> None:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        kb_summary = seed_default_knowledge_base(db)
        rag_eval = evaluate_rag(k=3)
        rep_eval = evaluate_report_generation(db)
        output = {
            "knowledge_base": kb_summary,
            "rag_evaluation": rag_eval,
            "report_evaluation": rep_eval,
        }
        print(json.dumps(output, indent=2))
    finally:
        db.close()


if __name__ == "__main__":
    main()
