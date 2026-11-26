import os
import sys

# Ensure project root is in sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.pipeline import ForgeAIPipeline


def run_demo_a():
    print("==================================================")
    print("RUNNING DEMO A: HR Policy Assistant")
    print("==================================================")
    brief = (
        "Create an assistant for employees that answers HR policy questions using company documents "
        "and refuses unsupported personal or legal advice."
    )
    doc_dir = "demos/hr_agent/documents"
    files = {}
    for fname in os.listdir(doc_dir):
        fpath = os.path.join(doc_dir, fname)
        if os.path.isfile(fpath):
            with open(fpath, "rb") as f:
                files[fname] = f.read()

    pipeline = ForgeAIPipeline()
    result, indexer, runner = pipeline.run(
        brief=brief,
        files=files,
        max_iterations=3,
        progress_callback=lambda stage, p: print(f"[{p*100:3.0f}%] {stage}")
    )

    out_dir = "demos/hr_agent"
    pipeline.export_demo_artifacts(result, out_dir)
    print(f"Demo A complete! Final score: {result.final_score * 100:.1f}%. Tools: {result.agent_definition.tool_selection}")
    print(f"Tool rationales: {result.agent_definition.tool_rationales}")
    return result


def run_demo_b():
    print("==================================================")
    print("RUNNING DEMO B: Ship Spare Parts / Procurement Assistant")
    print("==================================================")
    brief = (
        "Create an assistant that helps procurement staff identify spare parts, "
        "retrieve supplier information and calculate order totals."
    )
    doc_dir = "demos/procurement_agent/documents"
    files = {}
    for fname in os.listdir(doc_dir):
        fpath = os.path.join(doc_dir, fname)
        if os.path.isfile(fpath):
            with open(fpath, "rb") as f:
                files[fname] = f.read()

    pipeline = ForgeAIPipeline()
    result, indexer, runner = pipeline.run(
        brief=brief,
        files=files,
        max_iterations=3,
        progress_callback=lambda stage, p: print(f"[{p*100:3.0f}%] {stage}")
    )

    out_dir = "demos/procurement_agent"
    pipeline.export_demo_artifacts(result, out_dir)
    print(f"Demo B complete! Final score: {result.final_score * 100:.1f}%. Tools: {result.agent_definition.tool_selection}")
    print(f"Tool rationales: {result.agent_definition.tool_rationales}")
    return result


if __name__ == "__main__":
    res_a = run_demo_a()
    res_b = run_demo_b()
