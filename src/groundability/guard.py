from typing import Dict, List, Optional
from src.llm import LLMClient
from src.models import GroundabilityReport, StructuredRequirements
from src.retrieval.indexer import DocumentIndexer


class GroundabilityGuard:
    """
    Evaluates whether uploaded documents contain sufficient factual grounding
    to support requested capabilities, flagging ungrounded or partially grounded requirements.
    """

    def __init__(self, llm_client: Optional[LLMClient] = None):
        self.llm = llm_client or LLMClient()

    def analyze(
        self,
        requirements: StructuredRequirements,
        indexer: DocumentIndexer
    ) -> GroundabilityReport:
        supported: List[str] = []
        partially_supported: List[str] = []
        unsupported: List[str] = list(requirements.unsupported_requirements)
        reasoning: Dict[str, str] = {}

        for unsup in requirements.unsupported_requirements:
            reasoning[unsup] = "Requirement explicitly flagged during intake as absent from the knowledge base."

        # Evaluate must_answer and scope items
        items_to_check = set(requirements.scope + requirements.must_answer)

        for item in items_to_check:
            # Query indexer for evidence
            passages = indexer.retrieve(item, top_k=3)
            max_score = max([p.score for p in passages], default=0.0)

            # Analyze term overlap
            query_words = set(w.lower() for w in item.split() if len(w) > 3)
            doc_words = set()
            for p in passages:
                doc_words.update(w.lower() for w in p.text.split())
            overlap = query_words.intersection(doc_words)
            overlap_ratio = len(overlap) / max(len(query_words), 1)

            if max_score > 0.12 or overlap_ratio >= 0.5:
                supported.append(item)
                matched_doc = passages[0].doc_name if passages else "documents"
                reasoning[item] = f"Sufficient grounding found in {matched_doc} (retrieval score: {max_score:.2f})."
            elif max_score > 0.04 or overlap_ratio > 0.2:
                partially_supported.append(item)
                matched_doc = passages[0].doc_name if passages else "documents"
                reasoning[item] = f"Partial grounding in {matched_doc} (score: {max_score:.2f}); details may be incomplete."
            else:
                unsupported.append(item)
                reasoning[item] = "No verifiable supporting passages or relevant keywords found in uploaded documents."

        # Verify tool/capability grounding
        for cap in requirements.required_capabilities:
            if cap == "tabular_csv_lookup" and not indexer.raw_csvs:
                unsupported.append(cap)
                reasoning[cap] = "CSV lookup capability requested, but no CSV files were uploaded."
            elif cap == "document_retrieval" and not indexer.chunks:
                unsupported.append(cap)
                reasoning[cap] = "Document retrieval requested, but no indexable text was extracted."
            else:
                supported.append(cap)
                reasoning[cap] = "Capability supported by system architecture and ingested files."

        return GroundabilityReport(
            supported_requirements=sorted(list(set(supported))),
            partially_supported_requirements=sorted(list(set(partially_supported))),
            unsupported_requirements=sorted(list(set(unsupported))),
            reasoning=reasoning
        )
