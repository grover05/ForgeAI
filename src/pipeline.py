import json
import os
from typing import Any, Callable, Dict, List, Optional, Tuple
import yaml
from pydantic import BaseModel, ConfigDict

from src.evaluator.eval_generator import EvalGenerator
from src.generator.generator import AgentGenerator
from src.groundability.guard import GroundabilityGuard
from src.intake.interviewer import IntakeInterviewer
from src.judge.judge import HybridJudge
from src.llm import LLMClient
from src.models import (
    AgentDefinition,
    EvalCase,
    GroundabilityReport,
    IterationAudit,
    SingleEvalResult,
    StructuredRequirements,
)
from src.optimizer.optimizer import CriticOptimizer
from src.reporting.reporter import QualityReporter
from src.retrieval.indexer import DocumentIndexer
from src.runner.runner import AgentRunner
from src.tools.registry import ToolRegistry


class ForgeAIPipelineResult(BaseModel):
    requirements: StructuredRequirements
    groundability: GroundabilityReport
    agent_definition: AgentDefinition
    eval_cases: List[EvalCase]
    audit_trail: List[IterationAudit]
    final_results: List[SingleEvalResult]
    quality_report_md: str
    baseline_score: float
    final_score: float

    model_config = ConfigDict(arbitrary_types_allowed=True)


class ForgeAIPipeline:
    """
    Master pipeline orchestrating the end-to-end ForgeAI process:
    Intake -> Groundability -> Generator -> Evals -> Runner -> Judge -> Classifier -> Optimizer -> Report.
    """

    def __init__(self, llm_client: Optional[LLMClient] = None):
        self.llm = llm_client or LLMClient()
        self.tool_registry = ToolRegistry()
        self.intake = IntakeInterviewer(self.llm)
        self.guard = GroundabilityGuard(self.llm)
        self.generator = AgentGenerator(self.llm, self.tool_registry)
        self.eval_gen = EvalGenerator(self.llm)
        self.judge = HybridJudge()
        self.optimizer = CriticOptimizer(self.judge, self.tool_registry)
        self.reporter = QualityReporter()

    def run(
        self,
        brief: str,
        files: Dict[str, bytes],
        clarification_answers: Optional[Dict[str, str]] = None,
        max_iterations: int = 3,
        progress_callback: Optional[Callable[[str, float], None]] = None
    ) -> Tuple[ForgeAIPipelineResult, DocumentIndexer, AgentRunner]:
        def notify(stage: str, frac: float):
            if progress_callback:
                progress_callback(stage, frac)

        # 1. Ingestion
        notify("Ingesting documents and building vector index...", 0.10)
        indexer = DocumentIndexer()
        document_types = []
        for fname, raw_bytes in files.items():
            indexer.ingest_file(fname, content_bytes=raw_bytes)
            ext = os.path.splitext(fname)[1].lstrip(".")
            if ext:
                document_types.append(ext)
        indexer.build_index()

        # 2. Intake Interviewer
        notify("Analyzing brief and generating structured requirements...", 0.25)
        requirements = self.intake.process(
            brief=brief,
            document_texts=indexer.raw_documents,
            clarification_answers=clarification_answers
        )

        # 3. Groundability Guard
        notify("Executing Groundability Guard check across documents...", 0.40)
        groundability = self.guard.analyze(
            requirements=requirements,
            indexer=indexer
        )

        # 4. Agent Generator
        notify("Synthesizing declarative agent specification and selecting tools...", 0.55)
        agent_def = self.generator.generate(
            brief=brief,
            requirements=requirements,
            groundability=groundability,
            document_types=document_types
        )

        # 5. Eval Generator
        notify("Generating comprehensive evaluation test cases (min 20)...", 0.70)
        eval_cases = self.eval_gen.generate_evals(
            indexer=indexer,
            requirements=requirements,
            groundability=groundability,
            agent_def=agent_def,
            min_cases=20
        )

        # 6. Critic-Optimizer Loop
        notify("Running Agent Runner, Hybrid Judge, and Critic-Optimizer Loop...", 0.85)
        optimized_agent, audit_trail, final_results = self.optimizer.run_optimization_loop(
            agent_def=agent_def,
            indexer=indexer,
            eval_cases=eval_cases,
            max_iterations=max_iterations
        )

        # 7. Quality Reporting
        notify("Compiling Quality & Performance Report...", 0.95)
        quality_report = self.reporter.generate_report(
            agent_def=optimized_agent,
            requirements=requirements,
            audit_trail=audit_trail,
            final_results=final_results
        )

        baseline_score = audit_trail[0].score_before if audit_trail else (
            sum(r.score for r in final_results) / len(final_results) if final_results else 0.0
        )
        final_score = (
            sum(r.score for r in final_results) / len(final_results) if final_results else 0.0
        )

        runner = AgentRunner(
            agent_def=optimized_agent,
            indexer=indexer,
            tool_registry=self.tool_registry,
            llm_client=self.llm
        )

        result = ForgeAIPipelineResult(
            requirements=requirements,
            groundability=groundability,
            agent_definition=optimized_agent,
            eval_cases=eval_cases,
            audit_trail=audit_trail,
            final_results=final_results,
            quality_report_md=quality_report,
            baseline_score=round(baseline_score, 3),
            final_score=round(final_score, 3)
        )

        notify("Pipeline execution complete!", 1.0)
        return result, indexer, runner

    def export_demo_artifacts(self, result: ForgeAIPipelineResult, output_dir: str):
        """
        Saves all structured artifacts into the designated directory.
        """
        os.makedirs(output_dir, exist_ok=True)

        with open(os.path.join(output_dir, "requirements.json"), "w", encoding="utf-8") as f:
            json.dump(result.requirements.model_dump(), f, indent=2)

        with open(os.path.join(output_dir, "groundability_report.json"), "w", encoding="utf-8") as f:
            json.dump(result.groundability.model_dump(), f, indent=2)

        with open(os.path.join(output_dir, "agent_definition.json"), "w", encoding="utf-8") as f:
            json.dump(result.agent_definition.model_dump(), f, indent=2)

        with open(os.path.join(output_dir, "agent_definition.yaml"), "w", encoding="utf-8") as f:
            yaml.dump(result.agent_definition.model_dump(), f, sort_keys=False)

        with open(os.path.join(output_dir, "evals.json"), "w", encoding="utf-8") as f:
            json.dump([e.model_dump() for e in result.eval_cases], f, indent=2)

        with open(os.path.join(output_dir, "iteration_logs.json"), "w", encoding="utf-8") as f:
            json.dump([a.model_dump() for a in result.audit_trail], f, indent=2)

        with open(os.path.join(output_dir, "quality_report.md"), "w", encoding="utf-8") as f:
            f.write(result.quality_report_md)
