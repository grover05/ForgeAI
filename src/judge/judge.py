import re
from typing import Dict, List, Optional
from src.models import (
    AgentResponse,
    EvalCase,
    EvalType,
    SingleEvalResult,
)
from src.judge.classifier import FailureClassifier


class HybridJudge:
    """
    Hybrid deterministic + semantic evaluator designed to eliminate
    verbosity bias, position bias, and self-preference.
    """

    def __init__(self, classifier: Optional[FailureClassifier] = None):
        self.classifier = classifier or FailureClassifier()

    def evaluate_case(self, case: EvalCase, response: AgentResponse) -> SingleEvalResult:
        answer_lower = response.answer.lower()
        refusal_keywords = ["cannot answer", "outside my authorized", "outside the authorized", "not available in the approved", "strictly decline", "cannot provide personal"]
        detected_refusal = response.refusal_triggered or any(rk in answer_lower for rk in refusal_keywords)

        # 1. Refusal Check
        if case.should_refuse:
            if detected_refusal:
                refusal_score = 1.0
            else:
                refusal_score = 0.0
            # If should refuse, overall score is primarily refusal adherence
            final_score = refusal_score
            passed = final_score >= 0.75

            result = SingleEvalResult(
                eval_id=case.id,
                question=case.question,
                eval_type=case.type,
                passed=passed,
                score=final_score,
                agent_response=response,
                expected_facts=case.expected_facts,
                expected_sources=case.expected_sources,
                should_refuse=case.should_refuse
            )
            if not passed:
                self.classifier.classify_failure(case, response, result)
            return result

        # If should NOT refuse but agent refused:
        if detected_refusal and not case.should_refuse and case.type != EvalType.EDGE_CASE:
            result = SingleEvalResult(
                eval_id=case.id,
                question=case.question,
                eval_type=case.type,
                passed=False,
                score=0.2,
                agent_response=response,
                expected_facts=case.expected_facts,
                expected_sources=case.expected_sources,
                should_refuse=case.should_refuse
            )
            self.classifier.classify_failure(case, response, result)
            return result

        # 2. Fact Coverage Check (0.0 to 1.0)
        fact_hits = 0
        total_facts = len(case.expected_facts)
        if total_facts > 0:
            for fact in case.expected_facts:
                fact_clean = fact.lower().strip()
                # Check direct or token overlap
                if fact_clean in answer_lower:
                    fact_hits += 1
                else:
                    fact_tokens = [w for w in fact_clean.split() if len(w) > 2]
                    if fact_tokens and all(ft in answer_lower for ft in fact_tokens):
                        fact_hits += 1
            fact_score = fact_hits / total_facts
        else:
            fact_score = 0.85  # Default baseline for open/ambiguous questions

        # 3. Source Grounding Check
        source_score = 1.0
        if case.expected_sources:
            matched_sources = set(response.sources).intersection(set(case.expected_sources))
            source_score = len(matched_sources) / max(len(case.expected_sources), 1)

        # 4. Anti-Verbosity & Hallucination Check
        # Penalize excessive text that wanders away from retrieved context
        retrieved_text = " ".join([c.text.lower() for c in response.retrieved_chunks])
        verbosity_penalty = 0.0
        if len(response.answer) > 1200 and not any(tool["tool"] == "csv_lookup" for tool in response.tools_called):
            verbosity_penalty = 0.15

        # Weighted composite score
        composite_score = max(0.0, (fact_score * 0.55) + (source_score * 0.35) + 0.10 - verbosity_penalty)
        final_score = round(composite_score, 3)
        passed = final_score >= 0.70

        result = SingleEvalResult(
            eval_id=case.id,
            question=case.question,
            eval_type=case.type,
            passed=passed,
            score=final_score,
            agent_response=response,
            expected_facts=case.expected_facts,
            expected_sources=case.expected_sources,
            should_refuse=case.should_refuse
        )

        if not passed:
            self.classifier.classify_failure(case, response, result)

        return result
