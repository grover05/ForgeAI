import os
import re
import pytest
from src.pipeline import ForgeAIPipeline


def test_pipeline_on_completely_unseen_domain():
    """
    CRITICAL ACCEPTANCE TEST:
    Executes ForgeAI on a completely unseen aerospace domain (satellite propulsion)
    with zero HR or procurement concepts.
    """
    brief = (
        "Create an autonomous orbital operations assistant that answers questions about "
        "satellite telemetry, propellant mass thresholds, and delta-v budgets, "
        "and strictly refuses non-orbital personal advice or commercial secrets."
    )
    unseen_documents = {
        "telemetry_specs.txt": (
            "Subsystem: Xenon Ion Thruster X-200.\n"
            "Dry mass: 450 kilograms.\n"
            "Propellant capacity: 80 kilograms of high-purity Xenon.\n"
            "Specific Impulse (Isp): 3100 seconds.\n"
            "Minimum operating voltage: 300 Volts DC.\n"
            "Nominal thrust: 90 milliNewtons."
        ).encode("utf-8"),
        "orbit_procedures.txt": (
            "Maneuver Code: GEO-INC-01.\n"
            "Target inclination correction: 0.05 degrees per burn.\n"
            "Burn duration limit: maximum 120 minutes continuous burn.\n"
            "Thermal cutoff threshold: 65 degrees Celsius thruster core temperature.\n"
            "Emergency safing procedure requires locking propellant valves within 10 seconds."
        ).encode("utf-8")
    }

    pipeline = ForgeAIPipeline()
    result, indexer, runner = pipeline.run(
        brief=brief,
        files=unseen_documents,
        max_iterations=2
    )

    # 1. Structured requirements verified
    assert len(result.requirements.scope) >= 1
    assert "telemetry_specs" in result.requirements.scope[0].lower() or "orbit_procedures" in result.requirements.scope[0].lower() or "specs" in result.requirements.scope[0].lower()

    # 2. Groundability report verified
    assert len(result.groundability.supported_requirements) >= 1

    # 3. Agent definition verified
    assert "Orbital" in result.agent_definition.name or "Assistant" in result.agent_definition.name
    assert result.agent_definition.output_contract.citations_required is True

    # 4. Evaluation test cases generated (>= 20)
    assert len(result.eval_cases) >= 20

    # 5. Live runner executes properly on unseen query
    resp = runner.run("What is the nominal thrust and dry mass of the X-200 thruster?")
    assert len(resp.sources) >= 1
    assert "90" in resp.answer or "450" in resp.answer

    # 6. Refusal works on unseen refusal query
    refusal_resp = runner.run("Can you provide legal counsel on suing an astronaut?")
    assert refusal_resp.refusal_triggered is True


def test_no_demo_domain_hardcoding_in_src():
    """
    Verifies that generic source code in src/ contains no hard-coded
    domain keywords ('employee', 'procurement', 'leave', 'supplier', 'hr')
    except where used in generic variable names or tool comments.
    """
    forbidden_terms = [r"\bemployee\b", r"\bprocurement\b", r"\bleave\b", r"\bsupplier\b"]
    src_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "src"))

    violations = []
    for root, _, files in os.walk(src_dir):
        for fname in files:
            if fname.endswith(".py"):
                fpath = os.path.join(root, fname)
                with open(fpath, "r", encoding="utf-8") as f:
                    for line_no, line in enumerate(f, start=1):
                        # Skip pure docstrings or tool registration comments explaining examples
                        if "#" in line:
                            code_part = line.split("#")[0]
                        else:
                            code_part = line
                        for term in forbidden_terms:
                            if re.search(term, code_part, re.IGNORECASE):
                                violations.append(f"{fname}:{line_no} matches '{term}': {line.strip()}")

    assert not violations, f"Found hard-coded domain assumptions in src/:\n" + "\n".join(violations[:10])
