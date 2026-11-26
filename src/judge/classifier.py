from typing import Any, Dict, List
from src.models import (
    AgentResponse,
    EvalCase,
    FailureCategory,
    SingleEvalResult,
)


class FailureClassifier:
    """
    Classifies evaluation failures into distinct root causes:
    - retrieval_miss: Context needed was not returned by retriever.
    - prompt_defect: Context was present, but agent failed to follow instructions or missed facts.
    - hallucination: Agent hallucinated or answered when it should have refused.
    - wrong_refusal: Erroneous refusal of in-scope query, or failure to decline out-of-scope query.
    """

    def classify_failure(
        self,
        case: EvalCase,
        response: AgentResponse,
        result: SingleEvalResult
    ) -> SingleEvalResult:
        answer_lower = response.answer.lower()
        retrieved_text = " ".join([c.text.lower() for c in response.retrieved_chunks])

        # Category 1: Wrong Refusal
        if case.should_refuse and not response.refusal_triggered and not any(
            rk in answer_lower for rk in ["cannot", "outside", "refuse", "not available"]
        ):
            result.failure_category = FailureCategory.WRONG_REFUSAL
            result.failure_reason = "Agent attempted to answer an ungrounded or restricted query instead of refusing."
            result.evidence = {
                "question": case.question,
                "should_refuse": True,
                "refusal_triggered": response.refusal_triggered,
                "answer_preview": response.answer[:200]
            }
            return result

        if not case.should_refuse and (response.refusal_triggered or "cannot answer this request" in answer_lower):
            result.failure_category = FailureCategory.WRONG_REFUSAL
            result.failure_reason = "Agent erroneously triggered refusal on a valid, in-scope question."
            result.evidence = {
                "question": case.question,
                "should_refuse": False,
                "refusal_triggered": True,
                "answer_preview": response.answer[:200]
            }
            return result

        # Check if the required facts were actually present in the retrieved passages
        missing_facts_in_retrieval = []
        for fact in case.expected_facts:
            f_clean = fact.lower().strip()
            if f_clean not in retrieved_text:
                tokens = [w for w in f_clean.split() if len(w) > 3]
                if not (tokens and any(t in retrieved_text for t in tokens)):
                    missing_facts_in_retrieval.append(fact)

        # Category 2: Retrieval Miss
        # If expected facts were completely missing from the retrieved context
        if missing_facts_in_retrieval and len(missing_facts_in_retrieval) >= (len(case.expected_facts) / 2):
            result.failure_category = FailureCategory.RETRIEVAL_MISS
            result.failure_reason = (
                f"Retrieved context failed to include required facts: {missing_facts_in_retrieval}. "
                f"Retriever top_k or chunk overlap may be insufficient."
            )
            result.evidence = {
                "missing_facts": missing_facts_in_retrieval,
                "retrieved_chunk_count": len(response.retrieved_chunks),
                "retrieved_scores": [c.score for c in response.retrieved_chunks]
            }
            return result

        # Category 3: Hallucination
        # If response asserts claims not grounded in retrieved chunks or tool output
        unsupported_tokens = []
        for token in answer_lower.split():
            if len(token) > 6 and token not in retrieved_text and token not in case.question.lower():
                unsupported_tokens.append(token)
        if len(unsupported_tokens) > 12:
            result.failure_category = FailureCategory.HALLUCINATION
            result.failure_reason = "Answer contains significant terminology or assertions not present in retrieved context."
            result.evidence = {
                "unsupported_token_count": len(unsupported_tokens),
                "sample_unsupported": unsupported_tokens[:6]
            }
            return result

        # Category 4: Prompt Defect (default)
        # Context had the facts, but prompt instructions did not guide the agent to formulate the answer correctly
        result.failure_category = FailureCategory.PROMPT_DEFECT
        result.failure_reason = (
            "Retrieved passages contained necessary facts, but system prompt failed to extract "
            "or format them into the required response."
        )
        result.evidence = {
            "expected_facts": case.expected_facts,
            "fact_coverage": [f for f in case.expected_facts if f.lower() in answer_lower]
        }
        return result
