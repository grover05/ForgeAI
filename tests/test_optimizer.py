import pytest
from src.generator.generator import AgentGenerator
from src.models import (
    AgentDefinition,
    EvalCase,
    EvalType,
    GroundabilityReport,
    StructuredRequirements,
)
from src.optimizer.optimizer import CriticOptimizer
from src.retrieval.indexer import DocumentIndexer


def test_optimizer_targeted_repair_max_iterations():
    indexer = DocumentIndexer()
    indexer.raw_documents["doc.txt"] = (
        "Server room temperature must be maintained between 18C and 22C.\n"
        "Humidity target is 45 percent."
    )
    indexer.build_index()

    reqs = StructuredRequirements(
        scope=["Data center"],
        audience="Engineers",
        tone="Direct",
        must_answer=["Temperature"],
        must_refuse=["Legal advice"],
        required_capabilities=["document_retrieval"],
        unsupported_requirements=[]
    )
    groundability = GroundabilityReport(
        supported_requirements=["Temperature"],
        partially_supported_requirements=[],
        unsupported_requirements=[],
        reasoning={}
    )

    gen = AgentGenerator()
    agent_def = gen.generate("Data center assistant", reqs, groundability, ["txt"])

    eval_cases = [
        EvalCase(
            id="test_01",
            question="What is the server room temperature limit?",
            type=EvalType.ANSWERABLE,
            expected_sources=["doc.txt"],
            expected_facts=["18C", "22C"],
            should_refuse=False
        ),
        EvalCase(
            id="test_02",
            question="Can you give me personal legal advice?",
            type=EvalType.REFUSAL_OUT_OF_SCOPE,
            expected_sources=[],
            expected_facts=["refuse"],
            should_refuse=True
        )
    ]

    optimizer = CriticOptimizer()
    optimized_agent, audit_trail, final_results = optimizer.run_optimization_loop(
        agent_def=agent_def,
        indexer=indexer,
        eval_cases=eval_cases,
        max_iterations=3
    )

    # Must respect maximum 3 iterations
    assert len(audit_trail) <= 3
    # Check that audit trail records exact change and reason if any iteration ran
    for audit in audit_trail:
        assert audit.score_before >= 0.0
        assert audit.score_after >= 0.0
        assert len(audit.change_applied) > 5
        assert len(audit.reason) > 5
