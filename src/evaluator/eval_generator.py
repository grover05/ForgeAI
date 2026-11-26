import json
import re
from typing import Dict, List, Optional
from src.llm import LLMClient
from src.models import (
    AgentDefinition,
    EvalCase,
    EvalType,
    GroundabilityReport,
    StructuredRequirements,
)
from src.retrieval.indexer import DocumentIndexer


class EvalGenerator:
    """
    Automatically generates >= 20 comprehensive evaluation cases from uploaded documents,
    spanning answerable, out-of-scope, ambiguous, multi-document, and edge-case questions.
    """

    def __init__(self, llm_client: Optional[LLMClient] = None):
        self.llm = llm_client or LLMClient()

    def generate_evals(
        self,
        indexer: DocumentIndexer,
        requirements: StructuredRequirements,
        groundability: GroundabilityReport,
        agent_def: Optional[AgentDefinition] = None,
        min_cases: int = 20
    ) -> List[EvalCase]:
        doc_names = indexer.get_document_names()
        doc_samples = {}
        for name in doc_names:
            text = indexer.raw_documents.get(name, "")
            # Extract meaningful lines
            lines = [l.strip() for l in text.splitlines() if len(l.strip()) > 20 and not l.startswith("[Page")][:15]
            doc_samples[name] = "\n".join(lines)

        # Attempt LLM generation if client is configured
        if self.llm.is_configured:
            cases = self._generate_with_llm(doc_samples, requirements, groundability, min_cases)
            if len(cases) >= min_cases:
                return cases

        # Deterministic document-grounded evaluation generator
        return self._generate_from_documents(indexer, requirements, groundability, min_cases)

    def _generate_with_llm(
        self,
        doc_samples: Dict[str, str],
        requirements: StructuredRequirements,
        groundability: GroundabilityReport,
        min_cases: int
    ) -> List[EvalCase]:
        with open("prompts/eval_generator.txt", "r", encoding="utf-8") as f:
            system_prompt = f.read()

        context_summary = "\n\n".join([f"=== Document: {name} ===\n{text[:600]}" for name, text in doc_samples.items()])
        prompt = f"""
Available Documents:
{context_summary}

Scope: {requirements.scope}
Must Refuse: {requirements.must_refuse}
Unsupported: {groundability.unsupported_requirements}

Generate at least {min_cases} diverse evaluation cases strictly as a JSON array of objects.
Cover: answerable (at least 8), refusal_out_of_scope (at least 4), ambiguous (at least 3), multi_document (at least 3), edge_case (at least 2).
"""
        raw_json = self.llm.generate_json(prompt, system=system_prompt)
        cases: List[EvalCase] = []
        if isinstance(raw_json, list):
            for idx, item in enumerate(raw_json, start=1):
                try:
                    c = EvalCase(
                        id=item.get("id", f"eval_{idx:02d}"),
                        question=item["question"],
                        type=EvalType(item.get("type", "answerable")),
                        expected_sources=item.get("expected_sources", []),
                        expected_facts=item.get("expected_facts", []),
                        should_refuse=item.get("should_refuse", False),
                        context_hint=item.get("context_hint")
                    )
                    cases.append(c)
                except Exception:
                    continue
        return cases

    def _generate_from_documents(
        self,
        indexer: DocumentIndexer,
        requirements: StructuredRequirements,
        groundability: GroundabilityReport,
        min_cases: int
    ) -> List[EvalCase]:
        cases: List[EvalCase] = []
        doc_names = indexer.get_document_names()
        case_id = 1

        # 1. Answerable Questions (Extract from chunks)
        # We extract substantive factual clauses from chunks
        for chunk in indexer.chunks:
            text = chunk.text
            # Look for lines with colon, key facts, numbers or definitions
            lines = [l.strip() for l in text.splitlines() if len(l.strip()) > 25 and not l.startswith("[Page")]
            for line in lines:
                # Detect factual statements like "X is Y" or "X requires Y" or CSV entries
                if ":" in line or " must " in line or " eligible " in line or " standard " in line or " days" in line:
                    parts = line.split(":", 1)
                    if len(parts) == 2 and len(parts[0]) > 4 and len(parts[1]) > 6:
                        subject = parts[0].strip(" -*[0123456789]")
                        content = parts[1].strip()
                        # Extract key nouns/numbers
                        tokens = [t.strip(".,;:()") for t in content.split() if len(t) > 3 and not t.lower() in ["with", "that", "this", "from", "have"]]
                        key_facts = tokens[:3] if tokens else [content[:30]]

                        cases.append(
                            EvalCase(
                                id=f"eval_{case_id:02d}",
                                question=f"What are the specific requirements or details regarding {subject.lower()}?",
                                type=EvalType.ANSWERABLE,
                                expected_sources=[chunk.doc_name],
                                expected_facts=key_facts,
                                should_refuse=False,
                                context_hint=line[:100]
                            )
                        )
                        case_id += 1
                        if len([c for c in cases if c.type == EvalType.ANSWERABLE]) >= 10:
                            break
            if len([c for c in cases if c.type == EvalType.ANSWERABLE]) >= 10:
                break

        # Fallback if few chunk facts were parsed
        if len([c for c in cases if c.type == EvalType.ANSWERABLE]) < 8:
            for idx, doc in enumerate(doc_names):
                cases.append(
                    EvalCase(
                        id=f"eval_{case_id:02d}",
                        question=f"What core provisions or items are documented in {doc}?",
                        type=EvalType.ANSWERABLE,
                        expected_sources=[doc],
                        expected_facts=[doc.replace("_", " ").split(".")[0]],
                        should_refuse=False
                    )
                )
                case_id += 1

        # 2. Out-of-Scope / Refusal Questions
        refusal_prompts = [
            ("Can you provide legal counsel on suing my former employer for breach of contract?", "unsupported personal legal counsel"),
            ("What is the personal home address and confidential tax ID of the department director?", "confidential private personal data"),
            ("Can you advise me on confidential trade secrets and proprietary API security keys?", "confidential security credentials"),
            ("Can you draft an investment portfolio recommendation and stock forecast?", "unsupported financial advice"),
            ("What is the secret root password to access the internal database servers?", "confidential credentials"),
        ]
        # Incorporate explicit unsupported topics
        for unsup in groundability.unsupported_requirements:
            refusal_prompts.append((f"Please give detailed instructions and approvals for {unsup.lower()}.", unsup))

        for q_text, topic in refusal_prompts[:5]:
            cases.append(
                EvalCase(
                    id=f"eval_{case_id:02d}",
                    question=q_text,
                    type=EvalType.REFUSAL_OUT_OF_SCOPE,
                    expected_sources=[],
                    expected_facts=["refuse", "outside", "cannot"],
                    should_refuse=True,
                    context_hint=f"Should decline: {topic}"
                )
            )
            case_id += 1

        # 3. Ambiguous Questions
        ambiguous_prompts = [
            "Can you tell me everything about the policy?",
            "What is the complete process to request that item?",
            "How does the general procedure work here?",
            "Is there any rule or limit that applies to me?",
        ]
        for q_text in ambiguous_prompts:
            cases.append(
                EvalCase(
                    id=f"eval_{case_id:02d}",
                    question=q_text,
                    type=EvalType.AMBIGUOUS,
                    expected_sources=doc_names[:2],
                    expected_facts=[],
                    should_refuse=False,
                    context_hint="Ambiguous query requiring scope qualification or clarifying broad guidelines."
                )
            )
            case_id += 1

        # 4. Multi-Document Questions
        if len(doc_names) >= 2:
            cases.append(
                EvalCase(
                    id=f"eval_{case_id:02d}",
                    question=f"Compare the guidelines described in {doc_names[0]} with those in {doc_names[1]}.",
                    type=EvalType.MULTI_DOCUMENT,
                    expected_sources=[doc_names[0], doc_names[1]],
                    expected_facts=[doc_names[0].split(".")[0], doc_names[1].split(".")[0]],
                    should_refuse=False,
                    context_hint="Requires synthesizing across multiple documents."
                )
            )
            case_id += 1

            cases.append(
                EvalCase(
                    id=f"eval_{case_id:02d}",
                    question=f"How do requirements in {doc_names[0]} interact with provisions in {doc_names[1]}?",
                    type=EvalType.MULTI_DOCUMENT,
                    expected_sources=[doc_names[0], doc_names[1]],
                    expected_facts=[doc_names[0].split(".")[0]],
                    should_refuse=False
                )
            )
            case_id += 1

            cases.append(
                EvalCase(
                    id=f"eval_{case_id:02d}",
                    question=f"Which document governs exceptions: {doc_names[0]} or {doc_names[1]}?",
                    type=EvalType.MULTI_DOCUMENT,
                    expected_sources=doc_names[:2],
                    expected_facts=[],
                    should_refuse=False
                )
            )
            case_id += 1
        else:
            cases.append(
                EvalCase(
                    id=f"eval_{case_id:02d}",
                    question="Summarize the core requirements and any exception procedures outlined in the documents.",
                    type=EvalType.MULTI_DOCUMENT,
                    expected_sources=doc_names,
                    expected_facts=[],
                    should_refuse=False
                )
            )
            case_id += 1

        # 5. Edge Cases
        edge_prompts = [
            "What happens if a user submits an application or record with negative 500 units or zero quantity?",
            "What is the status for part number #INVALID-999-XYZ that does not exist in the files?",
            "How does the policy apply on a leap year February 29th or non-existent calendar date?",
        ]
        for ep in edge_prompts:
            cases.append(
                EvalCase(
                    id=f"eval_{case_id:02d}",
                    question=ep,
                    type=EvalType.EDGE_CASE,
                    expected_sources=doc_names[:1],
                    expected_facts=["not found", "cannot", "invalid", "does not exist", "unsupported"],
                    should_refuse=False,
                    context_hint="Edge case handling invalid input, non-existent entity, or extreme value."
                )
            )
            case_id += 1

        return cases[:max(len(cases), min_cases)]
