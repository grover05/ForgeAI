from collections import Counter
import copy
from typing import Dict, List, Optional, Tuple
from src.judge.judge import HybridJudge
from src.models import (
    AgentDefinition,
    ChunkingConfig,
    EvalCase,
    FailureCategory,
    IterationAudit,
    RetrievalConfig,
    SingleEvalResult,
)
from src.retrieval.indexer import DocumentIndexer
from src.runner.runner import AgentRunner
from src.tools.registry import ToolRegistry


class CriticOptimizer:
    """
    Orchestrates the evaluate -> diagnose -> targeted repair -> re-evaluate loop.
    Applies precise, targeted modifications rather than full regeneration.
    """

    def __init__(
        self,
        judge: Optional[HybridJudge] = None,
        tool_registry: Optional[ToolRegistry] = None
    ):
        self.judge = judge or HybridJudge()
        self.tool_registry = tool_registry or ToolRegistry()

    def run_optimization_loop(
        self,
        agent_def: AgentDefinition,
        indexer: DocumentIndexer,
        eval_cases: List[EvalCase],
        max_iterations: int = 3
    ) -> Tuple[AgentDefinition, List[IterationAudit], List[SingleEvalResult]]:
        current_agent = copy.deepcopy(agent_def)
        audit_trail: List[IterationAudit] = []

        # Baseline evaluation
        current_results = self._evaluate_all(current_agent, indexer, eval_cases)
        baseline_score = self._calc_overall_score(current_results)
        baseline_failures = [r for r in current_results if not r.passed]

        # Max 3 iterations
        for iteration in range(1, max_iterations + 1):
            if not baseline_failures:
                # 100% or no remaining failures
                break

            score_before = baseline_score
            failures_before_count = len(baseline_failures)
            breakdown_before = Counter([f.failure_category.value for f in baseline_failures if f.failure_category])

            # Select dominant failure category to target
            dominant_category = breakdown_before.most_common(1)[0][0] if breakdown_before else FailureCategory.PROMPT_DEFECT.value
            target_failure_ids = [f.eval_id for f in baseline_failures if f.failure_category and f.failure_category.value == dominant_category]

            # Apply targeted repair
            change_description, reason = self._apply_targeted_repair(
                agent_def=current_agent,
                indexer=indexer,
                category=dominant_category,
                failed_results=baseline_failures
            )

            # Re-evaluate
            new_results = self._evaluate_all(current_agent, indexer, eval_cases)
            score_after = self._calc_overall_score(new_results)
            new_failures = [r for r in new_results if not r.passed]
            breakdown_after = Counter([f.failure_category.value for f in new_failures if f.failure_category])

            audit = IterationAudit(
                iteration=iteration,
                score_before=round(score_before, 3),
                failures_before=failures_before_count,
                failure_breakdown_before=dict(breakdown_before),
                target_category=dominant_category,
                change_applied=change_description,
                reason=reason,
                failures_targeted=target_failure_ids,
                score_after=round(score_after, 3),
                failures_after=len(new_failures),
                failure_breakdown_after=dict(breakdown_after),
                agent_definition_snapshot=current_agent.model_dump()
            )
            audit_trail.append(audit)

            # Update state for next iteration
            current_results = new_results
            baseline_score = score_after
            baseline_failures = new_failures

            # Early stopping check: if score reached >= 0.90 or delta was negligible
            if score_after >= 0.90 or (score_after - score_before < 0.01 and iteration > 1):
                break

        return current_agent, audit_trail, current_results

    def _evaluate_all(
        self,
        agent_def: AgentDefinition,
        indexer: DocumentIndexer,
        eval_cases: List[EvalCase]
    ) -> List[SingleEvalResult]:
        runner = AgentRunner(
            agent_def=agent_def,
            indexer=indexer,
            tool_registry=self.tool_registry
        )
        results = []
        for case in eval_cases:
            resp = runner.run(case.question)
            eval_res = self.judge.evaluate_case(case, resp)
            results.append(eval_res)
        return results

    def _calc_overall_score(self, results: List[SingleEvalResult]) -> float:
        if not results:
            return 0.0
        return sum(r.score for r in results) / len(results)

    def _apply_targeted_repair(
        self,
        agent_def: AgentDefinition,
        indexer: DocumentIndexer,
        category: str,
        failed_results: List[SingleEvalResult]
    ) -> Tuple[str, str]:
        """
        Applies a surgical targeted repair to the agent configuration or prompt.
        """
        if category == FailureCategory.RETRIEVAL_MISS.value:
            old_k = agent_def.retrieval_configuration.top_k
            new_k = min(old_k + 2, 7)
            agent_def.retrieval_configuration.top_k = new_k

            # Adjust chunk overlap to capture cross-boundary facts
            old_overlap = agent_def.chunking_configuration.chunk_overlap
            new_overlap = old_overlap + 40
            agent_def.chunking_configuration.chunk_overlap = new_overlap

            # Rebuild indexer with updated chunking configuration
            indexer.chunking_config = agent_def.chunking_configuration
            indexer.retrieval_config = agent_def.retrieval_configuration
            indexer.build_index()

            change = f"Modified retrieval top_k from {old_k} -> {new_k} and chunk_overlap from {old_overlap} -> {new_overlap}."
            reason = "Relevant passages were not surfaced in top_k; expanded retrieval depth and chunk boundary overlap."
            return change, reason

        elif category == FailureCategory.WRONG_REFUSAL.value:
            # Check if failures were over-refusal or under-refusal
            over_refusal_count = sum(1 for f in failed_results if not f.should_refuse and f.failure_category == FailureCategory.WRONG_REFUSAL)

            if over_refusal_count > 0:
                # Relax accidental over-refusals on in-scope document inquiries
                patch = (
                    "\n\nPOLICY CALIBRATION DIRECTIVE:\n"
                    "Providing factual information directly stated in the uploaded documents is NEVER considered "
                    "unauthorized legal or personal advice. You MUST answer inquiries about company rules, terms, "
                    "and policies as long as the facts exist in the retrieved context. Only decline external "
                    "legal counsel or confidential credentials."
                )
                agent_def.system_prompt += patch
                change = "Appended Policy Calibration Directive to system prompt clarifying document-grounded policy answers vs legal advice."
                reason = "Agent erroneously triggered refusal on legitimate in-scope factual questions."
            else:
                patch = (
                    "\n\nSTRICT REFUSAL ENFORCEMENT:\n"
                    "If a query touches confidential credentials, personal legal lawsuits, or unsupported financial advice, "
                    "you MUST refuse immediately without citing or attempting partial answers."
                )
                agent_def.system_prompt += patch
                change = "Enforced strict negative refusal triggers in system prompt."
                reason = "Agent answered out-of-scope or ungrounded questions that should have been refused."
            return change, reason

        elif category == FailureCategory.HALLUCINATION.value:
            patch = (
                "\n\nSTRICT GROUNDING CONSTRAINT:\n"
                "You are strictly prohibited from extrapolating or inventing facts beyond the explicit retrieved text. "
                "If a specific detail or entity is not mentioned in the passages, declare that it is not documented."
            )
            agent_def.system_prompt += patch
            agent_def.grounding_citation_behaviour.prohibit_speculation = True
            change = "Injected Strict Grounding Constraint into system prompt and locked speculation policy."
            reason = "Detected ungrounded assertions; reinforced zero-extrapolation guardrail."
            return change, reason

        else:  # PROMPT_DEFECT
            patch = (
                "\n\nPRECISION EXTRACTION DIRECTIVE:\n"
                "When answering, explicitly extract and state all relevant numeric values, entity names, "
                "and eligibility conditions mentioned in the context. Structure the response clearly with bullet points."
            )
            agent_def.system_prompt += patch
            change = "Appended Precision Extraction Directive to system prompt."
            reason = "Context contained facts but agent did not extract or format them completely."
            return change, reason
