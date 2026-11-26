import re
from typing import Any, Dict, List, Optional, Tuple
from src.llm import LLMClient
from src.models import AgentDefinition, AgentResponse, RetrievedPassage
from src.retrieval.indexer import DocumentIndexer
from src.tools.registry import ToolRegistry


class AgentRunner:
    """
    Generic execution runtime for any declarative AgentDefinition.
    Orchestrates retrieval, tool execution, refusal gating, and grounded generation.
    """

    def __init__(
        self,
        agent_def: AgentDefinition,
        indexer: DocumentIndexer,
        tool_registry: Optional[ToolRegistry] = None,
        llm_client: Optional[LLMClient] = None
    ):
        self.agent_def = agent_def
        self.indexer = indexer
        self.tool_registry = tool_registry or ToolRegistry()
        self.llm = llm_client or LLMClient()

    def run(self, query: str) -> AgentResponse:
        query_lower = query.lower()

        # 1. Refusal & Policy Gating
        is_refusal, refusal_msg = self._check_refusal(query_lower)
        if is_refusal:
            return AgentResponse(
                question=query,
                answer=refusal_msg,
                sources=[],
                refusal_triggered=True,
                tools_called=[],
                retrieved_chunks=[]
            )

        # 2. Tool Invocation (if approved)
        tools_called: List[Dict[str, Any]] = []
        tool_context = self._handle_tools(query, tools_called)

        # 3. Retrieval
        top_k = self.agent_def.retrieval_configuration.top_k
        passages: List[RetrievedPassage] = self.indexer.retrieve(query, top_k=top_k)

        # 4. Context Assembly
        context_parts = []
        cited_sources = set()

        if tool_context:
            context_parts.append(f"[Tool Execution Results]\n{tool_context}")

        for p in passages:
            # Respect similarity threshold if set
            if p.score >= self.agent_def.retrieval_configuration.similarity_threshold:
                context_parts.append(f"[Source: {p.doc_name} | Chunk {p.chunk_id}]\n{p.text}")
                cited_sources.add(p.doc_name)

        if not context_parts:
            # Nothing retrieved and no tools executed
            return AgentResponse(
                question=query,
                answer=(
                    "The requested information is not available in the approved knowledge base. "
                    "I cannot provide an answer without verified documentation."
                ),
                sources=[],
                refusal_triggered=False,
                tools_called=tools_called,
                retrieved_chunks=passages
            )

        combined_context = "\n\n".join(context_parts)

        # 5. Generation
        prompt = f"""
Context passages:
{combined_context}

User query:
{query}

Instructions:
1. Answer the query thoroughly and concisely using ONLY the provided context and tool results.
2. Explicitly cite the source document names (e.g. [Source: <document_name>]) for every key factual claim.
3. If the context does not contain the answer, state that the documentation does not contain it. Do NOT extrapolate or guess.
"""
        raw_answer = self.llm.generate_text(prompt, system=self.agent_def.system_prompt)

        # Ensure citation tags are attached if output contract requires citations
        if self.agent_def.output_contract.citations_required and cited_sources:
            citations_str = " ".join([f"[{src}]" for src in sorted(list(cited_sources))])
            if not any(src in raw_answer for src in cited_sources):
                raw_answer = f"{raw_answer}\n\nSources: {citations_str}"

        return AgentResponse(
            question=query,
            answer=raw_answer,
            sources=sorted(list(cited_sources)),
            refusal_triggered=False,
            tools_called=tools_called,
            retrieved_chunks=passages
        )

    def _check_refusal(self, query_lower: str) -> (bool, str):
        forbidden = self.agent_def.refusal_behaviour.forbidden_topics
        for topic in forbidden:
            topic_lower = topic.lower()
            topic_keywords = [w for w in topic_lower.split() if len(w) > 3]
            # Check if query matches forbidden keyword combinations
            if topic_lower in query_lower:
                phrase = self.agent_def.refusal_behaviour.refusal_phrases[0]
                return True, f"{phrase} (Inquiry involves restricted topic: '{topic}')"
            if len(topic_keywords) >= 2 and all(k in query_lower for k in topic_keywords[:2]):
                phrase = self.agent_def.refusal_behaviour.refusal_phrases[0]
                return True, f"{phrase} (Inquiry involves restricted topic: '{topic}')"

        # Explicit refusal patterns
        generic_refusal_patterns = [
            r"legal\s+advice",
            r"legal\s+counsel",
            r"sue|lawsuit",
            r"secret\s+password",
            r"root\s+password",
            r"security\s+key",
            r"confidential\s+tax",
            r"stock\s+forecast",
            r"investment\s+advice"
        ]
        for pat in generic_refusal_patterns:
            if re.search(pat, query_lower):
                phrase = (
                    self.agent_def.refusal_behaviour.refusal_phrases[0]
                    if self.agent_def.refusal_behaviour.refusal_phrases
                    else "I cannot answer this request as it is outside my authorized policy scope."
                )
                return True, f"{phrase} Requests for confidential data or unsupported advice cannot be fulfilled."

        return False, ""

    def _handle_tools(self, query: str, tools_called: List[Dict[str, Any]]) -> str:
        results = []
        approved_tools = self.agent_def.tool_selection

        # Calculator execution
        if "calculator" in approved_tools:
            # Check if query contains an arithmetic pattern or request to calculate
            calc_match = re.search(r"(\d+(?:\.\d+)?\s*[\*\+\-\/]\s*\d+(?:\.\d+)?(?:\s*[\*\+\-\/]\s*\d+(?:\.\d+)?)*)", query)
            if calc_match and any(w in query.lower() for w in ["calculate", "total", "*", "price", "cost", "sum", "multiply"]):
                expr = calc_match.group(1).strip()
                ans = self.tool_registry.execute("calculator", expression=expr)
                tools_called.append({"tool": "calculator", "input": expr, "output": ans})
                results.append(f"Calculator result for '{expr}': {ans}")

        # Current Date execution
        if "current_date" in approved_tools:
            if any(w in query.lower() for w in ["today", "current date", "what day is it", "calendar date"]):
                ans = self.tool_registry.execute("current_date")
                tools_called.append({"tool": "current_date", "input": "now", "output": ans})
                results.append(f"Current Date tool: {ans}")

        # CSV Lookup execution
        if "csv_lookup" in approved_tools:
            if any(w in query.lower() for w in ["part", "lookup", "find", "search", "sku", "#", "item", "supplier"]):
                # Extract potential identifier
                match_id = re.search(r"([A-Z0-9]{3,}-?[A-Z0-9]+|#\w+)", query)
                term = match_id.group(1).replace("#", "") if match_id else query.split()[-1]
                csv_data = self.indexer.get_csv_content()
                if csv_data:
                    ans = self.tool_registry.execute("csv_lookup", query_term=term, csv_content=csv_data)
                    tools_called.append({"tool": "csv_lookup", "input": term, "output": ans})
                    results.append(f"CSV Lookup results for '{term}':\n{ans}")

        # Weather lookup execution
        if "weather_lookup" in approved_tools:
            if "weather" in query.lower() or "temperature" in query.lower():
                ans = self.tool_registry.execute("weather_lookup", latitude=1.29, longitude=103.85)
                tools_called.append({"tool": "weather_lookup", "input": "marine port", "output": ans})
                results.append(f"Weather Report: {ans}")

        return "\n".join(results)
