import io
import json
import os
import sys
import yaml
import streamlit as st

# Ensure project root is in sys.path
sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))

from src.models import (
    AgentDefinition,
    EvalCase,
    EvalType,
    GroundabilityReport,
    IterationAudit,
    SingleEvalResult,
    StructuredRequirements,
)
from src.pipeline import ForgeAIPipeline, ForgeAIPipelineResult
from src.regression.regression import RegressionTester
from src.retrieval.indexer import DocumentIndexer
from src.runner.runner import AgentRunner
from src.tools.registry import ToolRegistry

st.set_page_config(
    page_title="ForgeAI — The Agent That Builds Agents",
    page_icon="🛠️",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom minimal clean styling
st.markdown("""
<style>
    .metric-card {
        background-color: #f8f9fa;
        border: 1px solid #e9ecef;
        border-radius: 6px;
        padding: 16px;
        margin-bottom: 12px;
    }
    .status-badge {
        display: inline-block;
        padding: 3px 8px;
        border-radius: 4px;
        font-size: 12px;
        font-weight: 600;
    }
</style>
""", unsafe_allow_html=True)


def load_demo_data(demo_name: str):
    base_dir = os.path.join("demos", demo_name)
    doc_dir = os.path.join(base_dir, "documents")
    files = {}
    if os.path.exists(doc_dir):
        for fname in os.listdir(doc_dir):
            fpath = os.path.join(doc_dir, fname)
            if os.path.isfile(fpath):
                with open(fpath, "rb") as f:
                    files[fname] = f.read()
    return files


# Sidebar: Configuration & Demos
st.sidebar.title("ForgeAI")
st.sidebar.caption("The Autonomous Agent Builder & Evaluation Engine")
st.sidebar.markdown("---")

st.sidebar.subheader("Quick-Load Pre-Built Demos")
demo_choice = st.sidebar.radio(
    "Choose a preset scenario:",
    ["Custom Input", "Demo A: HR Policy Assistant", "Demo B: Procurement Assistant"]
)

brief_input = ""
uploaded_files_dict = {}

if demo_choice == "Demo A: HR Policy Assistant":
    brief_input = (
        "Create an assistant for employees that answers HR policy questions using company documents "
        "and refuses unsupported personal or legal advice."
    )
    uploaded_files_dict = load_demo_data("hr_agent")
    st.sidebar.success(f"Loaded {len(uploaded_files_dict)} HR documents.")
elif demo_choice == "Demo B: Procurement Assistant":
    brief_input = (
        "Create an assistant that helps procurement staff identify spare parts, "
        "retrieve supplier information and calculate order totals."
    )
    uploaded_files_dict = load_demo_data("procurement_agent")
    st.sidebar.success(f"Loaded {len(uploaded_files_dict)} Procurement documents & CSV.")

st.sidebar.markdown("---")
max_iterations = st.sidebar.slider("Max Optimization Iterations", min_value=1, max_value=3, value=3)

# Main Header
st.title("ForgeAI — The Agent That Builds Agents")
st.markdown(
    "**Input a high-level natural language brief and reference documents.** "
    "ForgeAI autonomously derives structured requirements, validates groundability, selects minimal tools, "
    "synthesizes an executable agent, generates 20+ evaluations, diagnoses failures, and runs targeted optimizations."
)

col_input1, col_input2 = st.columns([1, 1])

with col_input1:
    st.subheader("1. Agent Brief")
    brief_text = st.text_area(
        "Natural-language agent specification:",
        value=brief_input,
        height=140,
        placeholder="e.g. Create an assistant that answers policy questions and declines personal advice..."
    )

with col_input2:
    st.subheader("2. Upload Documents")
    uploaded_files = st.file_uploader(
        "Upload PDF, TXT, MD, or CSV reference files:",
        type=["pdf", "txt", "md", "csv"],
        accept_multiple_files=True
    )
    if uploaded_files:
        for uf in uploaded_files:
            uploaded_files_dict[uf.name] = uf.read()

    if uploaded_files_dict:
        st.write(f"**Loaded Files ({len(uploaded_files_dict)}):** {', '.join(uploaded_files_dict.keys())}")

run_button = st.button("🚀 Run ForgeAI Pipeline", type="primary", use_container_width=True)

# Pipeline Execution
if run_button:
    if not brief_text.strip():
        st.error("Please enter a one-paragraph agent brief.")
    elif not uploaded_files_dict:
        st.error("Please upload at least one document or select a demo preset.")
    else:
        progress_bar = st.progress(0.0)
        status_text = st.empty()

        def update_progress(stage: str, frac: float):
            progress_bar.progress(frac)
            status_text.info(f"**Pipeline Stage:** {stage}")

        pipeline = ForgeAIPipeline()
        result, indexer, runner = pipeline.run(
            brief=brief_text,
            files=uploaded_files_dict,
            max_iterations=max_iterations,
            progress_callback=update_progress
        )

        st.session_state["pipeline_result"] = result
        st.session_bar = progress_bar.empty()
        status_text.success("✅ ForgeAI pipeline run completed successfully!")

# Results Display
if "pipeline_result" in st.session_state:
    res: ForgeAIPipelineResult = st.session_state["pipeline_result"]

    # Reconstruct indexer & runner for interactive usage
    indexer = DocumentIndexer(
        chunking_config=res.agent_definition.chunking_configuration,
        retrieval_config=res.agent_definition.retrieval_configuration
    )
    for fname, content in uploaded_files_dict.items():
        indexer.ingest_file(fname, content_bytes=content)
    indexer.build_index()

    runner = AgentRunner(
        agent_def=res.agent_definition,
        indexer=indexer,
        tool_registry=ToolRegistry()
    )

    st.markdown("---")
    st.subheader("Pipeline Results & Quality Trajectory")

    # High-level Metrics Row
    m_col1, m_col2, m_col3, m_col4 = st.columns(4)
    with m_col1:
        st.metric("Initial Baseline Score", f"{res.baseline_score * 100:.1f}%")
    with m_col2:
        st.metric("Final Score", f"{res.final_score * 100:.1f}%", delta=f"{(res.final_score - res.baseline_score) * 100:.1f}%")
    with m_col3:
        passed_tests = sum(1 for r in res.final_results if r.passed)
        st.metric("Tests Passing", f"{passed_tests} / {len(res.final_results)}")
    with m_col4:
        st.metric("Optimization Iterations", len(res.audit_trail))

    # Tabs Interface
    tab_overview, tab_reqs, tab_agent, tab_evals, tab_audit, tab_report, tab_chat, tab_regression = st.tabs([
        "📊 Execution Overview",
        "📋 Requirements & Groundability",
        "🤖 Agent Definition",
        "🧪 Generated Evals (20+)",
        "🔄 Iteration History",
        "📄 Quality Report",
        "💬 Interactive Agent Chat",
        "🔁 Regression Mode"
    ])

    # Tab 1: Execution Overview
    with tab_overview:
        st.markdown("### Engineering Scorecard & Pipeline Progression")
        st.write(f"**Agent Name:** `{res.agent_definition.name}` (`{res.agent_definition.agent_id}`)")

        col_it1, col_it2 = st.columns(2)
        with col_it1:
            st.markdown("#### Initial Benchmark")
            st.write(f"- Baseline Score: **{res.baseline_score * 100:.1f}%**")
            initial_failures = res.audit_trail[0].failures_before if res.audit_trail else sum(1 for r in res.final_results if not r.passed)
            st.write(f"- Initial Failures: **{initial_failures}**")
            if res.audit_trail:
                st.write("**Initial Breakdown:**")
                for cat, cnt in res.audit_trail[0].failure_breakdown_before.items():
                    st.write(f"  - `{cat}`: {cnt}")

        with col_it2:
            st.markdown("#### Final Benchmark")
            st.write(f"- Final Grounded Score: **{res.final_score * 100:.1f}%**")
            remaining_fail_count = sum(1 for r in res.final_results if not r.passed)
            st.write(f"- Remaining Diagnosed Failures: **{remaining_fail_count}**")
            final_breakdown = {}
            for r in res.final_results:
                if not r.passed and r.failure_category:
                    final_breakdown[r.failure_category.value] = final_breakdown.get(r.failure_category.value, 0) + 1
            if final_breakdown:
                st.write("**Remaining Breakdown:**")
                for cat, cnt in final_breakdown.items():
                    st.write(f"  - `{cat}`: {cnt}")

        st.markdown("#### Selected Operational Tools & Explainability")
        if res.agent_definition.tool_selection:
            for tool in res.agent_definition.tool_selection:
                rationale = res.agent_definition.tool_rationales.get(tool, "Selected based on capability match.")
                st.success(f"**Tool Attached:** `{tool}`\n\n*Rationale:* {rationale}")
        else:
            st.info("No external tools attached. Agent relies purely on verified document retrieval (safe default).")

    # Tab 2: Requirements & Groundability
    with tab_reqs:
        c_req, c_grd = st.columns(2)
        with c_req:
            st.markdown("### Structured Requirements")
            st.json(res.requirements.model_dump())
            if res.requirements.clarification_qa:
                st.markdown("#### Clarification Q&A (<= 5 questions)")
                for item in res.requirements.clarification_qa:
                    st.write(f"**Q:** {item['question']}")
                    st.write(f"**A:** {item['answer']}")

        with c_grd:
            st.markdown("### Groundability Guard Report")
            st.write("**Supported Capabilities:**")
            for sup in res.groundability.supported_requirements:
                st.markdown(f"- ✅ `{sup}`")

            if res.groundability.partially_supported_requirements:
                st.write("**Partially Supported:**")
                for psup in res.groundability.partially_supported_requirements:
                    st.markdown(f"- ⚠️ `{psup}`")

            if res.groundability.unsupported_requirements:
                st.write("**Unsupported (Ungrounded) Requirements Flagged:**")
                for unsup in res.groundability.unsupported_requirements:
                    st.markdown(f"- ❌ `{unsup}`")

            st.write("**Factual Grounding Evidence:**")
            st.json(res.groundability.reasoning)

    # Tab 3: Agent Definition
    with tab_agent:
        st.markdown("### Declarative Agent Definition (YAML / JSON)")
        st.caption("Universal declarative specification generated by ForgeAI.")
        tab_yaml, tab_json = st.tabs(["YAML View", "JSON View"])
        with tab_yaml:
            st.code(yaml.dump(res.agent_definition.model_dump(), sort_keys=False), language="yaml")
        with tab_json:
            st.code(json.dumps(res.agent_definition.model_dump(), indent=2), language="json")

    # Tab 4: Generated Evals
    with tab_evals:
        st.markdown(f"### Generated Evaluation Suite ({len(res.eval_cases)} Cases)")
        st.caption("Automatically synthesized across 5 distinct test categories.")

        eval_filter = st.selectbox(
            "Filter by category:",
            ["All", "answerable", "refusal_out_of_scope", "ambiguous", "multi_document", "edge_case"]
        )

        filtered_results = [
            r for r in res.final_results
            if eval_filter == "All" or r.eval_type.value == eval_filter
        ]

        for r in filtered_results:
            status_icon = "✅ PASS" if r.passed else "❌ FAIL"
            with st.expander(f"{status_icon} | [{r.eval_type.value}] {r.question}"):
                st.write(f"**Score:** `{r.score * 100:.1f}%`")
                st.write(f"**Expected Sources:** {r.expected_sources or 'None (Refusal)'}")
                st.write(f"**Expected Facts / Criteria:** {r.expected_facts}")
                st.write(f"**Should Refuse:** `{r.should_refuse}`")
                st.markdown("**Agent Actual Response:**")
                st.info(r.agent_response.answer)
                if not r.passed:
                    st.error(f"**Failure Category:** `{r.failure_category.value if r.failure_category else 'unknown'}`\n\n**Diagnosis:** {r.failure_reason}")
                    if r.evidence:
                        st.json(r.evidence)

    # Tab 5: Iteration History
    with tab_audit:
        st.markdown("### Critic-Optimizer Audit Trail")
        if res.audit_trail:
            for audit in res.audit_trail:
                st.markdown(f"#### Iteration {audit.iteration}")
                col_a1, col_a2 = st.columns([1, 2])
                with col_a1:
                    st.metric("Score Before", f"{audit.score_before * 100:.1f}%")
                    st.metric("Score After", f"{audit.score_after * 100:.1f}%", delta=f"{(audit.score_after - audit.score_before) * 100:.1f}%")
                    st.write(f"**Target Category:** `{audit.target_category}`")
                    st.write(f"**Failures Targeted:** {audit.failures_targeted}")
                with col_a2:
                    st.info(f"**Targeted Change Applied:**\n{audit.change_applied}")
                    st.write(f"**Engineering Rationale:** {audit.reason}")
                st.markdown("---")
        else:
            st.info("No repair iterations required. Agent passed benchmark requirements on baseline run.")

    # Tab 6: Quality Report
    with tab_report:
        st.markdown(res.quality_report_md)

    # Tab 7: Interactive Chat Runner
    with tab_chat:
        st.markdown(f"### Live Test Runner: {res.agent_definition.name}")
        st.caption("Interact directly with the generated agent loaded into the generic AgentRunner runtime.")

        user_query = st.text_input("Enter a test query for this agent:", placeholder="Ask anything within or outside scope...")
        if st.button("Send Query"):
            if user_query.strip():
                with st.spinner("Executing AgentRunner..."):
                    chat_resp = runner.run(user_query)
                    st.markdown("#### Agent Answer")
                    st.write(chat_resp.answer)

                    c_meta1, c_meta2 = st.columns(2)
                    with c_meta1:
                        st.write(f"**Refusal Triggered:** `{chat_resp.refusal_triggered}`")
                        st.write(f"**Cited Sources:** {chat_resp.sources or 'None'}")
                    with c_meta2:
                        st.write(f"**Tools Invoked:** {chat_resp.tools_called or 'None'}")

                    if chat_resp.retrieved_chunks:
                        with st.expander(f"Retrieved Passages ({len(chat_resp.retrieved_chunks)})"):
                            for idx, p in enumerate(chat_resp.retrieved_chunks, 1):
                                st.markdown(f"**Passage {idx}** | `{p.doc_name}` (score: {p.score:.2f})")
                                st.caption(p.text)

    # Tab 8: Regression Tester
    with tab_regression:
        st.markdown("### Regression Testing Mode (Bonus Feature)")
        st.caption("Verify that modifications or document updates do not cause previously passing evaluations to fail.")

        st.write("Upload an updated document set to test for backward-compatibility regressions:")
        reg_files = st.file_uploader("Upload Updated Documents:", accept_multiple_files=True, key="reg_uploader")

        if st.button("Run Regression Suite"):
            if not reg_files:
                st.warning("Please upload updated documents to evaluate regressions against.")
            else:
                with st.spinner("Ingesting updated documents and re-running evaluation suite..."):
                    new_indexer = DocumentIndexer(
                        chunking_config=res.agent_definition.chunking_configuration,
                        retrieval_config=res.agent_definition.retrieval_configuration
                    )
                    for rf in reg_files:
                        new_indexer.ingest_file(rf.name, content_bytes=rf.read())
                    new_indexer.build_index()

                    reg_tester = RegressionTester()
                    reg_report = reg_tester.run_regression_test(
                        new_agent_def=res.agent_definition,
                        new_indexer=new_indexer,
                        old_eval_cases=res.eval_cases,
                        old_results=res.final_results
                    )

                    st.markdown("#### Regression Test Results")
                    col_r1, col_r2, col_r3 = st.columns(3)
                    with col_r1:
                        st.metric("Total Tests Re-Run", reg_report["total_evaluated"])
                    with col_r2:
                        st.metric("Old Accuracy Score", f"{reg_report['old_score'] * 100:.1f}%")
                    with col_r3:
                        st.metric("New Accuracy Score", f"{reg_report['new_score'] * 100:.1f}%", delta=f"{(reg_report['new_score'] - reg_report['old_score']) * 100:.1f}%")

                    if reg_report["regressions"]:
                        st.error(f"⚠️ Detected {reg_report['regression_count']} Regressions!")
                        for reg in reg_report["regressions"]:
                            st.write(f"- **`{reg['eval_id']}`**: {reg['question']}")
                            st.caption(f"Reason: {reg['failure_reason']} (Score: {reg['previous_score']:.2f} -> {reg['new_score']:.2f})")
                    else:
                        st.success("✅ Zero regressions detected across all test cases.")
