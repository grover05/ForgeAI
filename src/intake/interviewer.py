import re
from typing import Dict, List, Optional
from src.llm import LLMClient
from src.models import StructuredRequirements


class IntakeInterviewer:
    """
    Intake Interviewer parses natural-language briefs and uploaded documents,
    formulating structured requirements and identifying necessary clarification questions (<= 5).
    """

    def __init__(self, llm_client: Optional[LLMClient] = None):
        self.llm = llm_client or LLMClient()

    def process(
        self,
        brief: str,
        document_texts: Dict[str, str],
        clarification_answers: Optional[Dict[str, str]] = None
    ) -> StructuredRequirements:
        """
        Processes brief + documents and returns StructuredRequirements.
        """
        doc_summaries = []
        for name, text in document_texts.items():
            first_lines = "\n".join(text.splitlines()[:10])
            doc_summaries.append(f"--- Document: {name} ---\n{first_lines[:400]}")
        docs_summary_str = "\n\n".join(doc_summaries)

        prompt = f"""
Agent Brief:
{brief}

Available Uploaded Documents:
{docs_summary_str}

Clarification Answers Provided (if any):
{clarification_answers or 'None'}

Generate the structured requirements for this AI agent in valid JSON according to the schema:
{{
  "scope": ["list", "of", "in-scope", "topics"],
  "audience": "target audience description",
  "tone": "communication tone",
  "must_answer": ["specific topic areas agent must answer"],
  "must_refuse": ["types of queries the agent must strictly decline"],
  "required_capabilities": ["capabilities or tools needed"],
  "unsupported_requirements": ["any requested capabilities that uploaded documents cannot support"],
  "clarification_qa": []
}}
"""
        with open("prompts/intake.txt", "r", encoding="utf-8") as f:
            system_prompt = f.read()

        raw_json = self.llm.generate_json(prompt, system=system_prompt)
        if raw_json and "scope" in raw_json:
            try:
                # Cap clarification questions to at most 5
                if "clarification_qa" in raw_json and len(raw_json["clarification_qa"]) > 5:
                    raw_json["clarification_qa"] = raw_json["clarification_qa"][:5]
                return StructuredRequirements(**raw_json)
            except Exception:
                pass

        # Robust heuristic fallback
        return self._heuristic_requirements(brief, document_texts, clarification_answers)

    def _heuristic_requirements(
        self,
        brief: str,
        document_texts: Dict[str, str],
        clarification_answers: Optional[Dict[str, str]] = None
    ) -> StructuredRequirements:
        brief_lower = brief.lower()
        doc_names = list(document_texts.keys())
        all_text = " ".join(document_texts.values()).lower()

        # Extract scope from brief and documents
        scope = []
        for name in doc_names:
            base = re.sub(r"\.[^.]+$", "", name).replace("_", " ").title()
            scope.append(f"{base} documentation")

        # Refusal topics extraction
        must_refuse = []
        if "refuse" in brief_lower:
            match = re.search(r"refuse[s]?\s+([^.]+)", brief_lower)
            if match:
                must_refuse.append(match.group(1).strip())
        must_refuse.extend(["unsupported personal or legal advice", "confidential credentials and internal keys", "unverified speculation"])

        # Capabilities extraction
        capabilities = ["document_retrieval", "grounded_answering"]
        if "calculate" in brief_lower or "total" in brief_lower:
            capabilities.append("numerical_calculation")
        if any(name.endswith(".csv") for name in doc_names) or "lookup" in brief_lower:
            capabilities.append("tabular_csv_lookup")
        if "date" in brief_lower or "schedule" in brief_lower:
            capabilities.append("current_date_lookup")

        # Unsupported requirements detection
        unsupported = []
        if "legal advice" in brief_lower and "legal" not in all_text:
            unsupported.append("Personal legal counsel")
        if "salary" in brief_lower and "salary" not in all_text:
            unsupported.append("Individual salary and payroll records")

        # Clarification questions (<= 5, only if ambiguous)
        clarification_qa = []
        if not clarification_answers and ("advice" in brief_lower or "policy" in brief_lower):
            clarification_qa.append({
                "question": "Should the agent strictly cite the document name for every policy clause stated?",
                "answer": "Yes, citations with exact document and section references are required."
            })

        return StructuredRequirements(
            scope=scope if scope else ["General domain documentation"],
            audience="Authorized internal staff and end-users",
            tone="Objective, professional, concise, and strictly grounded",
            must_answer=[f"Questions directly answerable from {name}" for name in doc_names],
            must_refuse=must_refuse,
            required_capabilities=capabilities,
            unsupported_requirements=unsupported,
            clarification_qa=clarification_qa[:5]
        )
