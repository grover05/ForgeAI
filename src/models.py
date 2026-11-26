from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class StructuredRequirements(BaseModel):
    scope: List[str] = Field(default_factory=list)
    audience: str = ""
    tone: str = ""
    must_answer: List[str] = Field(default_factory=list)
    must_refuse: List[str] = Field(default_factory=list)
    required_capabilities: List[str] = Field(default_factory=list)
    unsupported_requirements: List[str] = Field(default_factory=list)
    clarification_qa: List[Dict[str, str]] = Field(
        default_factory=list,
        description="At most 5 clarification questions and answers when needed."
    )


class GroundabilityReport(BaseModel):
    supported_requirements: List[str] = Field(default_factory=list)
    partially_supported_requirements: List[str] = Field(default_factory=list)
    unsupported_requirements: List[str] = Field(default_factory=list)
    reasoning: Dict[str, str] = Field(default_factory=dict)


class ChunkingConfig(BaseModel):
    chunk_size: int = 500
    chunk_overlap: int = 50


class RetrievalConfig(BaseModel):
    top_k: int = 3
    similarity_threshold: float = 0.05
    search_type: str = "hybrid_tfidf"


class RefusalPolicy(BaseModel):
    policy_description: str
    refusal_phrases: List[str] = Field(default_factory=list)
    forbidden_topics: List[str] = Field(default_factory=list)


class OutputContract(BaseModel):
    format: str = "markdown"
    citations_required: bool = True
    tone: str = "professional"


class GroundingPolicy(BaseModel):
    require_direct_evidence: bool = True
    cite_document_name: bool = True
    prohibit_speculation: bool = True


class AgentDefinition(BaseModel):
    agent_id: str
    name: str
    description: str
    system_prompt: str
    scope: List[str] = Field(default_factory=list)
    refusal_behaviour: RefusalPolicy
    chunking_configuration: ChunkingConfig = Field(default_factory=ChunkingConfig)
    retrieval_configuration: RetrievalConfig = Field(default_factory=RetrievalConfig)
    tool_selection: List[str] = Field(default_factory=list)
    tool_rationales: Dict[str, str] = Field(default_factory=dict)
    output_contract: OutputContract = Field(default_factory=OutputContract)
    grounding_citation_behaviour: GroundingPolicy = Field(default_factory=GroundingPolicy)


class DocumentChunk(BaseModel):
    doc_name: str
    chunk_id: int
    text: str
    metadata: Dict[str, Any] = Field(default_factory=dict)


class RetrievedPassage(BaseModel):
    doc_name: str
    chunk_id: int
    text: str
    score: float
    metadata: Dict[str, Any] = Field(default_factory=dict)


class EvalType(str, Enum):
    ANSWERABLE = "answerable"
    REFUSAL_OUT_OF_SCOPE = "refusal_out_of_scope"
    AMBIGUOUS = "ambiguous"
    MULTI_DOCUMENT = "multi_document"
    EDGE_CASE = "edge_case"


class EvalCase(BaseModel):
    id: str
    question: str
    type: EvalType
    expected_sources: List[str] = Field(default_factory=list)
    expected_facts: List[str] = Field(default_factory=list)
    should_refuse: bool = False
    context_hint: Optional[str] = None


class AgentResponse(BaseModel):
    question: str
    answer: str
    sources: List[str] = Field(default_factory=list)
    refusal_triggered: bool = False
    tools_called: List[Dict[str, Any]] = Field(default_factory=list)
    retrieved_chunks: List[RetrievedPassage] = Field(default_factory=list)


class FailureCategory(str, Enum):
    RETRIEVAL_MISS = "retrieval_miss"
    PROMPT_DEFECT = "prompt_defect"
    HALLUCINATION = "hallucination"
    WRONG_REFUSAL = "wrong_refusal"


class SingleEvalResult(BaseModel):
    eval_id: str
    question: str
    eval_type: EvalType
    passed: bool
    score: float
    failure_category: Optional[FailureCategory] = None
    failure_reason: Optional[str] = None
    evidence: Optional[Dict[str, Any]] = None
    agent_response: AgentResponse
    expected_facts: List[str] = Field(default_factory=list)
    expected_sources: List[str] = Field(default_factory=list)
    should_refuse: bool = False


class IterationAudit(BaseModel):
    iteration: int
    score_before: float
    failures_before: int
    failure_breakdown_before: Dict[str, int]
    target_category: Optional[str] = None
    change_applied: str
    reason: str
    failures_targeted: List[str] = Field(default_factory=list)
    score_after: float
    failures_after: int
    failure_breakdown_after: Dict[str, int]
    agent_definition_snapshot: Dict[str, Any] = Field(default_factory=dict)
