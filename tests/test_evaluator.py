import pytest
from src.evaluator.eval_generator import EvalGenerator
from src.models import EvalType, GroundabilityReport, StructuredRequirements
from src.retrieval.indexer import DocumentIndexer


def test_automatic_eval_generation_minimum_count_and_types():
    indexer = DocumentIndexer()
    indexer.raw_documents["rules.txt"] = (
        "Item 1: Storage Limit is 50 Gigabytes per user.\n"
        "Item 2: Password must be 16 characters.\n"
        "Item 3: Account Expiry is 90 days after inactivity.\n"
        "Item 4: Annual audit is mandatory on October 1st.\n"
    )
    indexer.raw_documents["specs.txt"] = (
        "Server model: Nova-800\n"
        "Rack capacity: 42 Units\n"
        "Power supply: Redundant 1200W\n"
    )
    indexer.build_index()

    reqs = StructuredRequirements(
        scope=["System administration", "Server hardware"],
        audience="Admins",
        tone="Technical",
        must_answer=["Storage limit", "Server model"],
        must_refuse=["Personal financial investment advice"],
        required_capabilities=["document_retrieval"],
        unsupported_requirements=[]
    )
    groundability = GroundabilityReport(
        supported_requirements=["Storage limit", "Server model"],
        partially_supported_requirements=[],
        unsupported_requirements=["Personal financial investment advice"],
        reasoning={}
    )

    eval_gen = EvalGenerator()
    evals = eval_gen.generate_evals(indexer, reqs, groundability, min_cases=20)

    # Must generate at least 20 cases
    assert len(evals) >= 20

    # Must cover required categories
    eval_types = {e.type for e in evals}
    assert EvalType.ANSWERABLE in eval_types
    assert EvalType.REFUSAL_OUT_OF_SCOPE in eval_types
    assert EvalType.AMBIGUOUS in eval_types
    assert EvalType.MULTI_DOCUMENT in eval_types
    assert EvalType.EDGE_CASE in eval_types

    # Validate schema fields
    for e in evals:
        assert e.id.startswith("eval_")
        assert len(e.question) > 5
        if e.type == EvalType.REFUSAL_OUT_OF_SCOPE:
            assert e.should_refuse is True
