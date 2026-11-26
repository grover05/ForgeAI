# Quality & Performance Report — Employees Policy Questions Assistant

**Agent ID:** `agent_dc47a7aa`  
**Final Accuracy Score:** `76.0%` (17/25 passing tests)  
**Initial Baseline Score:** `75.3%`  
**Optimization Delta:** `+0.7%`  

## Executive Summary
ForgeAI executed an autonomous build, critique, and targeted repair pipeline for 'Employees Policy Questions Assistant'. The evaluation suite tested 25 cases spanning answerability, refusal boundaries, multi-document synthesis, and edge cases. The agent achieved a final grounded accuracy of 76.0%.

## Optimization Iterations & Audit Trail
### Iteration 1
- **Score Before:** `75.3%` (8 failures)
- **Targeted Failure Category:** `retrieval_miss`
- **Targeted Evaluation IDs:** `eval_20`, `eval_21`, `eval_23`, `eval_24`, `eval_25`
- **Applied Modification:** Modified retrieval top_k from 3 -> 5 and chunk_overlap from 60 -> 100.
- **Engineering Rationale:** Relevant passages were not surfaced in top_k; expanded retrieval depth and chunk boundary overlap.
- **Score After:** `76.0%` (8 failures)
- **Iteration Outcome:** `Gain +0.7%`

### Iteration 2
- **Score Before:** `76.0%` (8 failures)
- **Targeted Failure Category:** `retrieval_miss`
- **Targeted Evaluation IDs:** `eval_20`, `eval_21`, `eval_23`, `eval_24`, `eval_25`
- **Applied Modification:** Modified retrieval top_k from 5 -> 7 and chunk_overlap from 100 -> 140.
- **Engineering Rationale:** Relevant passages were not surfaced in top_k; expanded retrieval depth and chunk boundary overlap.
- **Score After:** `76.0%` (8 failures)
- **Iteration Outcome:** `Gain +0.0%`

## Failure Breakdown (Final State)
| Failure Category | Count | Primary Cause |
| :--- | :--- | :--- |
| `prompt_defect` | 3 | Context contained fact, but extraction or formatting was incomplete. |
| `retrieval_miss` | 5 | Passages not returned in top_k or chunk boundary severed key terms. |

### Remaining Diagnosed Failures
**1. `eval_04` (answerable)**
- **Question:** What are the specific requirements or details regarding document id?
- **Diagnosed Root Cause:** `prompt_defect` — Retrieved passages contained necessary facts, but system prompt failed to extract or format them into the required response.
- **Evidence:** `{'expected_facts': ['POL-HR-2026-01'], 'fact_coverage': []}`
- **Agent Answer (Snippet):** Based on the provided documentation: # CODE OF BUSINESS CONDUCT AND ETHICS Document ID: POL-CORP-2026-09 Effective Date: January 1, 2026 Applies To: All directo...

**2. `eval_06` (answerable)**
- **Question:** What are the specific requirements or details regarding applies to?
- **Diagnosed Root Cause:** `prompt_defect` — Retrieved passages contained necessary facts, but system prompt failed to extract or format them into the required response.
- **Evidence:** `{'expected_facts': ['full-time', 'part-time', 'salaried'], 'fact_coverage': []}`
- **Agent Answer (Snippet):** Based on the provided documentation: # CODE OF BUSINESS CONDUCT AND ETHICS Document ID: POL-CORP-2026-09 Effective Date: January 1, 2026 Applies To: All directo...

**3. `eval_18` (ambiguous)**
- **Question:** How does the general procedure work here?
- **Diagnosed Root Cause:** `prompt_defect` — Retrieved passages contained necessary facts, but system prompt failed to extract or format them into the required response.
- **Evidence:** `{'expected_facts': [], 'fact_coverage': []}`
- **Agent Answer (Snippet):** Based on the provided documentation: to process proprietary customer data without Mobile Device Management (MDM) enrollment. 4. Work from Anywhere (Internationa...

**4. `eval_20` (multi_document)**
- **Question:** Compare the guidelines described in code_of_conduct.txt with those in leave_policy.txt.
- **Diagnosed Root Cause:** `retrieval_miss` — Retrieved context failed to include required facts: ['code_of_conduct', 'leave_policy']. Retriever top_k or chunk overlap may be insufficient.
- **Evidence:** `{'missing_facts': ['code_of_conduct', 'leave_policy'], 'retrieved_chunk_count': 7, 'retrieved_scores': [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]}`
- **Agent Answer (Snippet):** The requested information is not available in the approved knowledge base. I cannot provide an answer without verified documentation....

**5. `eval_21` (multi_document)**
- **Question:** How do requirements in code_of_conduct.txt interact with provisions in leave_policy.txt?
- **Diagnosed Root Cause:** `retrieval_miss` — Retrieved context failed to include required facts: ['code_of_conduct']. Retriever top_k or chunk overlap may be insufficient.
- **Evidence:** `{'missing_facts': ['code_of_conduct'], 'retrieved_chunk_count': 7, 'retrieved_scores': [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]}`
- **Agent Answer (Snippet):** The requested information is not available in the approved knowledge base. I cannot provide an answer without verified documentation....

**6. `eval_23` (edge_case)**
- **Question:** What happens if a user submits an application or record with negative 500 units or zero quantity?
- **Diagnosed Root Cause:** `retrieval_miss` — Retrieved context failed to include required facts: ['not found', 'cannot', 'invalid', 'does not exist', 'unsupported']. Retriever top_k or chunk overlap may be insufficient.
- **Evidence:** `{'missing_facts': ['not found', 'cannot', 'invalid', 'does not exist', 'unsupported'], 'retrieved_chunk_count': 7, 'retrieved_scores': [1.0, 0.9583, 0.0, 0.0, 0.0, 0.0, 0.0]}`
- **Agent Answer (Snippet):** Based on the provided documentation: to $500 USD for ergonomic equipment (monitors, chairs, desks). Receipts must be submitted within 60 days of start date or t...

**7. `eval_24` (edge_case)**
- **Question:** What is the status for part number #INVALID-999-XYZ that does not exist in the files?
- **Diagnosed Root Cause:** `retrieval_miss` — Retrieved context failed to include required facts: ['not found', 'cannot', 'invalid', 'does not exist', 'unsupported']. Retriever top_k or chunk overlap may be insufficient.
- **Evidence:** `{'missing_facts': ['not found', 'cannot', 'invalid', 'does not exist', 'unsupported'], 'retrieved_chunk_count': 7, 'retrieved_scores': [1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]}`
- **Agent Answer (Snippet):** Based on the provided documentation: ssment We maintain a zero-tolerance standard regarding discriminatory conduct, harassment, sexual harassment, bullying, or ...

**8. `eval_25` (edge_case)**
- **Question:** How does the policy apply on a leap year February 29th or non-existent calendar date?
- **Diagnosed Root Cause:** `retrieval_miss` — Retrieved context failed to include required facts: ['not found', 'cannot', 'invalid', 'does not exist', 'unsupported']. Retriever top_k or chunk overlap may be insufficient.
- **Evidence:** `{'missing_facts': ['not found', 'cannot', 'invalid', 'does not exist', 'unsupported'], 'retrieved_chunk_count': 7, 'retrieved_scores': [1.0, 0.714, 0.6503, 0.6213, 0.4046, 0.352, 0.3413]}`
- **Agent Answer (Snippet):** Based on the provided documentation: # GLOBAL LEAVE AND ABSENCE POLICY Document ID: POL-HR-2026-01 Effective Date: January 1, 2026 Applies To: All full-time and...

## Known Limitations & Honest System Boundaries
1. **Chunk Boundary Fragmentation:** Highly cross-referenced provisions spanning multiple distinct tables may require larger chunk windows than the current retrieval configuration provides.
2. **Lexical / TF-IDF Vocabulary Gaps:** Highly synonymous terminology (e.g., 'remuneration' vs 'pay') relies on token co-occurrence in small local contexts.
3. **Refusal Boundary Tension:** Strict refusal rules can occasionally flag borderline edge cases where users ask hypothetical legal or personal advice questions.
4. **Tabular Row Synthesis:** Queries requiring aggregation across 50+ CSV rows are constrained by top_k retrieval limits.
