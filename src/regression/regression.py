from typing import Any, Dict, List, Optional, Tuple
from src.judge.judge import HybridJudge
from src.models import (
    AgentDefinition,
    EvalCase,
    SingleEvalResult,
)
from src.retrieval.indexer import DocumentIndexer
from src.runner.runner import AgentRunner
from src.tools.registry import ToolRegistry


class RegressionTester:
    """
    Executes an existing (baseline) evaluation suite against an updated agent and document index,
    identifying regressions where previously passing tests now fail.
    """

    def __init__(self, judge: Optional[HybridJudge] = None, tool_registry: Optional[ToolRegistry] = None):
        self.judge = judge or HybridJudge()
        self.tool_registry = tool_registry or ToolRegistry()

    def run_regression_test(
        self,
        new_agent_def: AgentDefinition,
        new_indexer: DocumentIndexer,
        old_eval_cases: List[EvalCase],
        old_results: List[SingleEvalResult]
    ) -> Dict[str, Any]:
        runner = AgentRunner(
            agent_def=new_agent_def,
            indexer=new_indexer,
            tool_registry=self.tool_registry
        )

        old_passed_map = {r.eval_id: r.passed for r in old_results}
        new_results: List[SingleEvalResult] = []
        regressions: List[Dict[str, Any]] = []
        improvements: List[Dict[str, Any]] = []

        for case in old_eval_cases:
            resp = runner.run(case.question)
            eval_res = self.judge.evaluate_case(case, resp)
            new_results.append(eval_res)

            was_passing = old_passed_map.get(case.id, False)
            is_passing = eval_res.passed

            if was_passing and not is_passing:
                regressions.append({
                    "eval_id": case.id,
                    "question": case.question,
                    "failure_category": eval_res.failure_category.value if eval_res.failure_category else "unknown",
                    "failure_reason": eval_res.failure_reason,
                    "previous_score": next((r.score for r in old_results if r.eval_id == case.id), 0.0),
                    "new_score": eval_res.score,
                    "new_answer": eval_res.agent_response.answer[:180]
                })
            elif not was_passing and is_passing:
                improvements.append({
                    "eval_id": case.id,
                    "question": case.question,
                    "new_score": eval_res.score
                })

        old_avg_score = sum(r.score for r in old_results) / max(len(old_results), 1)
        new_avg_score = sum(r.score for r in new_results) / max(len(new_results), 1)

        return {
            "total_evaluated": len(old_eval_cases),
            "old_score": round(old_avg_score, 3),
            "new_score": round(new_avg_score, 3),
            "regression_count": len(regressions),
            "improvement_count": len(improvements),
            "regressions": regressions,
            "improvements": improvements,
            "new_results": new_results
        }
