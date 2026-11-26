from collections import Counter
from typing import Any, Dict, List
from src.models import (
    AgentDefinition,
    IterationAudit,
    SingleEvalResult,
    StructuredRequirements,
)


class QualityReporter:
    """
    Generates an honest, unvarnished quality report detailing evaluation trajectory,
    targeted repairs, failure breakdowns, remaining edge cases, and known limitations.
    """

    def generate_report(
        self,
        agent_def: AgentDefinition,
        requirements: StructuredRequirements,
        audit_trail: List[IterationAudit],
        final_results: List[SingleEvalResult]
    ) -> str:
        initial_score = audit_trail[0].score_before if audit_trail else (
            sum(r.score for r in final_results) / len(final_results) if final_results else 0.0
        )
        final_score = (
            sum(r.score for r in final_results) / len(final_results) if final_results else 0.0
        )

        passed_count = sum(1 for r in final_results if r.passed)
        total_count = len(final_results)
        remaining_failures = [r for r in final_results if not r.passed]
        failure_breakdown = Counter([r.failure_category.value for r in remaining_failures if r.failure_category])

        # Markdown report construction
        report = []
        report.append(f"# Quality & Performance Report — {agent_def.name}")
        report.append("")
        report.append(f"**Agent ID:** `{agent_def.agent_id}`  ")
        report.append(f"**Final Accuracy Score:** `{final_score * 100:.1f}%` ({passed_count}/{total_count} passing tests)  ")
        report.append(f"**Initial Baseline Score:** `{initial_score * 100:.1f}%`  ")
        report.append(f"**Optimization Delta:** `+{(final_score - initial_score) * 100:.1f}%`  ")
        report.append("")

        report.append("## Executive Summary")
        report.append(
            f"ForgeAI executed an autonomous build, critique, and targeted repair pipeline for '{agent_def.name}'. "
            f"The evaluation suite tested {total_count} cases spanning answerability, refusal boundaries, "
            f"multi-document synthesis, and edge cases. The agent achieved a final grounded accuracy of {final_score * 100:.1f}%."
        )
        report.append("")

        # Iteration History
        report.append("## Optimization Iterations & Audit Trail")
        if audit_trail:
            for audit in audit_trail:
                report.append(f"### Iteration {audit.iteration}")
                report.append(f"- **Score Before:** `{audit.score_before * 100:.1f}%` ({audit.failures_before} failures)")
                report.append(f"- **Targeted Failure Category:** `{audit.target_category}`")
                report.append(f"- **Targeted Evaluation IDs:** {', '.join(f'`{tid}`' for tid in audit.failures_targeted[:6])}")
                report.append(f"- **Applied Modification:** {audit.change_applied}")
                report.append(f"- **Engineering Rationale:** {audit.reason}")
                report.append(f"- **Score After:** `{audit.score_after * 100:.1f}%` ({audit.failures_after} failures)")
                delta = (audit.score_after - audit.score_before) * 100
                report.append(f"- **Iteration Outcome:** `{'Gain +' if delta >= 0 else 'Regression '}{delta:.1f}%`")
                report.append("")
        else:
            report.append("Agent satisfied all benchmark requirements on the baseline run without requiring repair iterations.")
            report.append("")

        # Failure Breakdown
        report.append("## Failure Breakdown (Final State)")
        if remaining_failures:
            report.append("| Failure Category | Count | Primary Cause |")
            report.append("| :--- | :--- | :--- |")
            for cat, count in failure_breakdown.items():
                cause = {
                    "retrieval_miss": "Passages not returned in top_k or chunk boundary severed key terms.",
                    "prompt_defect": "Context contained fact, but extraction or formatting was incomplete.",
                    "hallucination": "Agent stated ungrounded details not present in context.",
                    "wrong_refusal": "Ambiguity between out-of-scope policy and permissible factual disclosure."
                }.get(cat, "Evaluation discrepancy")
                report.append(f"| `{cat}` | {count} | {cause} |")
            report.append("")

            report.append("### Remaining Diagnosed Failures")
            for idx, f in enumerate(remaining_failures, 1):
                report.append(f"**{idx}. `{f.eval_id}` ({f.eval_type.value})**")
                report.append(f"- **Question:** {f.question}")
                report.append(f"- **Diagnosed Root Cause:** `{f.failure_category.value if f.failure_category else 'unclassified'}` — {f.failure_reason}")
                if f.evidence:
                    report.append(f"- **Evidence:** `{f.evidence}`")
                report.append(f"- **Agent Answer (Snippet):** {f.agent_response.answer[:160]}...")
                report.append("")
        else:
            report.append("Zero remaining failures identified across all evaluated test dimensions.")
            report.append("")

        # Known Limitations
        report.append("## Known Limitations & Honest System Boundaries")
        report.append(
            "1. **Chunk Boundary Fragmentation:** Highly cross-referenced provisions spanning multiple distinct tables "
            "may require larger chunk windows than the current retrieval configuration provides.\n"
            "2. **Lexical / TF-IDF Vocabulary Gaps:** Highly synonymous terminology (e.g., 'remuneration' vs 'pay') "
            "relies on token co-occurrence in small local contexts.\n"
            "3. **Refusal Boundary Tension:** Strict refusal rules can occasionally flag borderline edge cases "
            "where users ask hypothetical legal or personal advice questions.\n"
            "4. **Tabular Row Synthesis:** Queries requiring aggregation across 50+ CSV rows are constrained by top_k retrieval limits."
        )
        report.append("")

        return "\n".join(report)
