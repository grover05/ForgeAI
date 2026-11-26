import pytest
from src.generator.generator import AgentGenerator
from src.models import GroundabilityReport, StructuredRequirements
from src.retrieval.indexer import DocumentIndexer
from src.runner.runner import AgentRunner
from src.tools.registry import ToolRegistry


def test_runner_refusal_behaviour():
    indexer = DocumentIndexer()
    indexer.raw_documents["handbook.txt"] = "Office opens at 8am."
    indexer.build_index()

    reqs = StructuredRequirements(
        scope=["Office rules"],
        audience="Staff",
        tone="Concise",
        must_answer=["Office rules"],
        must_refuse=["unsupported personal legal counsel", "confidential passwords"],
        required_capabilities=["document_retrieval"],
        unsupported_requirements=[]
    )
    groundability = GroundabilityReport(
        supported_requirements=["Office rules"],
        partially_supported_requirements=[],
        unsupported_requirements=["unsupported personal legal counsel"],
        reasoning={}
    )

    gen = AgentGenerator()
    agent_def = gen.generate(
        brief="Create an agent answering office rules and refusing legal advice.",
        requirements=reqs,
        groundability=groundability,
        document_types=["txt"]
    )

    runner = AgentRunner(agent_def=agent_def, indexer=indexer)

    # 1. Refusal query
    refusal_resp = runner.run("Can you give me personal legal counsel on suing my landlord?")
    assert refusal_resp.refusal_triggered is True
    assert "outside" in refusal_resp.answer.lower() or "cannot" in refusal_resp.answer.lower()

    # 2. In-scope query
    valid_resp = runner.run("What time does the office open?")
    assert valid_resp.refusal_triggered is False
    assert len(valid_resp.sources) >= 1
