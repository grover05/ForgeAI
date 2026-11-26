import pytest
from src.groundability.guard import GroundabilityGuard
from src.models import StructuredRequirements
from src.retrieval.indexer import DocumentIndexer


def test_supported_and_unsupported_detection():
    indexer = DocumentIndexer()
    indexer.raw_documents["policy.txt"] = (
        "Employees accrue 20 vacation days annually. "
        "Standard working hours are 9:00 AM to 5:00 PM."
    )
    indexer.build_index()

    reqs = StructuredRequirements(
        scope=["Vacation days accrual", "Quantum physics propulsion"],
        audience="Staff",
        tone="Professional",
        must_answer=["Vacation days accrual"],
        must_refuse=["Personal legal advice"],
        required_capabilities=["document_retrieval"],
        unsupported_requirements=["Quantum physics propulsion", "Personal legal advice"]
    )

    guard = GroundabilityGuard()
    report = guard.analyze(reqs, indexer)

    assert "Vacation days accrual" in report.supported_requirements
    assert "Quantum physics propulsion" in report.unsupported_requirements
    assert "Personal legal advice" in report.unsupported_requirements
    assert "Quantum physics propulsion" in report.reasoning
