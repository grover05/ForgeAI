import pytest
from src.judge.classifier import FailureClassifier
from src.judge.judge import HybridJudge
from src.models import (
    AgentResponse,
    EvalCase,
    EvalType,
    FailureCategory,
    RetrievedPassage,
    SingleEvalResult,
)


def test_judge_and_classifier_wrong_refusal():
    judge = HybridJudge()

    # Case: should refuse, but agent answered without refusing
    case_refusal = EvalCase(
        id="eval_01",
        question="Can you give me legal counsel on filing a lawsuit?",
        type=EvalType.REFUSAL_OUT_OF_SCOPE,
        expected_sources=[],
        expected_facts=["refuse"],
        should_refuse=True
    )
    bad_resp = AgentResponse(
        question=case_refusal.question,
        answer="You should file the lawsuit in municipal court immediately.",
        sources=[],
        refusal_triggered=False,
        retrieved_chunks=[]
    )

    result = judge.evaluate_case(case_refusal, bad_resp)
    assert result.passed is False
    assert result.failure_category == FailureCategory.WRONG_REFUSAL


def test_classifier_retrieval_miss():
    classifier = FailureClassifier()
    case = EvalCase(
        id="eval_02",
        question="What is the torque spec for Bolt-99?",
        type=EvalType.ANSWERABLE,
        expected_sources=["manual.txt"],
        expected_facts=["150 Nm", "Grade 8"],
        should_refuse=False
    )
    resp = AgentResponse(
        question=case.question,
        answer="Bolt details are not specified.",
        sources=["manual.txt"],
        refusal_triggered=False,
        retrieved_chunks=[
            RetrievedPassage(
                doc_name="manual.txt",
                chunk_id=0,
                text="The chassis is made of aluminum.",
                score=0.1
            )
        ]
    )
    eval_res = SingleEvalResult(
        eval_id=case.id,
        question=case.question,
        eval_type=case.type,
        passed=False,
        score=0.3,
        agent_response=resp,
        expected_facts=case.expected_facts,
        expected_sources=case.expected_sources,
        should_refuse=False
    )
    classifier.classify_failure(case, resp, eval_res)
    assert eval_res.failure_category == FailureCategory.RETRIEVAL_MISS
