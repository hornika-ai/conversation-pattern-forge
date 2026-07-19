"""Read-only Streamlit projection of the public corpus-wide synthetic run."""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from conversation_pattern_forge.adapters.parser_pack_v5 import (
    ADAPTER_VERSION,
    adapt_public_parser_shaped_pack,
)
from conversation_pattern_forge.corpus_discovery_pipeline import run_corpus_discovery
from conversation_pattern_forge.privacy.sharing_policy import safe_demo_mode_enabled
from conversation_pattern_forge.ui.demo_view_model import DemoViewModel, build_demo_view_model


SAFE_DEMO_MODE_DEFAULT = True
COMPONENT_STATUS = "implemented_public_synthetic_read_only"
RUN_BUTTON = "Run synthetic corpus discovery"


def _run_public_fixture() -> tuple[object, DemoViewModel]:
    if not safe_demo_mode_enabled():
        raise RuntimeError("Safe demo mode is required; no fixture was read.")
    root = Path(__file__).resolve().parents[3]
    fixture = root / "fixtures/synthetic/parser_pattern_discovery_pack"
    pack = adapt_public_parser_shaped_pack(fixture)
    result = run_corpus_discovery(
        pack,
        repository_root=root,
        adapter_version=ADAPTER_VERSION,
        approved_at="2026-07-19T00:00:00Z",
        segmentation_version="1.0.0",
    )
    return result, build_demo_view_model(result)


def _render_pairs(values: tuple[tuple[str, str], ...]) -> None:
    for label, value in values:
        st.text(f"{label}: {value}")


def _render_result(view: DemoViewModel) -> None:
    st.success(" · ".join(view.banners))
    columns = st.columns(len(view.counters))
    for column, (label, value) in zip(columns, view.counters, strict=True):
        column.metric(label, value)

    corpus_tab, patterns_tab, assessment_tab, workflow_tab, determinism_tab = st.tabs(
        ["Corpus", "Patterns & evidence", "Assessment", "Workflow proposal", "Determinism"]
    )
    with corpus_tab:
        st.subheader("Corpus-wide approval")
        st.text(f"approval_id: {view.approval_id}")
        st.text(f"scope: {view.approval_scope}")
        st.write("Retained conversations", list(view.retained_conversation_ids))
        st.info("Atlas candidates and clusters are diagnostic and non-filtering.")
        st.write("Diagnostic candidates", list(view.diagnostic_candidate_ids))
        st.write("Diagnostic clusters", list(view.diagnostic_cluster_ids))

    with patterns_tab:
        if not view.patterns:
            st.info(dict(view.empty_states)["patterns"])
        else:
            selected_id = st.selectbox(
                "Recurring pattern", tuple(item.pattern_id for item in view.patterns)
            )
            pattern = next(item for item in view.patterns if item.pattern_id == selected_id)
            st.text(f"distinct conversations: {pattern.distinct_conversation_count}")
            for evidence in pattern.evidence:
                st.subheader(evidence.occurrence_id)
                st.text(f"synthetic conversation: {evidence.conversation_id}")
                st.write("message refs", list(evidence.message_refs))
                for excerpt in evidence.excerpts:
                    st.code(excerpt)

    with assessment_tab:
        if not view.assessments:
            st.info(dict(view.empty_states)["assessment"])
        else:
            for assessment in view.assessments:
                st.subheader(assessment.assessment_id)
                st.text(f"route: {assessment.route}")
                st.text(f"status: {assessment.status} — {assessment.approval_label}")
                st.write(assessment.rationale)
                st.write("Uncertainties", list(assessment.uncertainties))

    with workflow_tab:
        if not view.workflows:
            st.info(dict(view.empty_states)["workflow"])
        else:
            for workflow in view.workflows:
                st.subheader(workflow.workflow_id)
                st.text(f"status: {workflow.status} — {workflow.approval_label}")
                for step in workflow.steps:
                    st.markdown(f"**{step.step_id}: {step.action}**")
                    st.text(f"{step.execution_mode} · {step.source}")
                    st.write(step.description)
                    st.write("Inputs", list(step.inputs))
                    st.write("Outputs", list(step.outputs))
                    st.write("Constraints", list(step.constraints))
                    st.write("evidence_occurrence_ids", list(step.evidence_occurrence_ids))

    with determinism_tab:
        st.subheader("Versions")
        _render_pairs(view.versions)
        st.subheader("Hashes")
        _render_pairs(view.hashes)
        st.subheader("Run status")
        _render_pairs(view.statuses)


def main() -> None:
    st.set_page_config(page_title="Conversation Pattern Forge", layout="wide")
    st.title("Conversation Pattern Forge — corpus-wide synthetic demo")
    if "cpf_demo_view" not in st.session_state:
        st.session_state.cpf_demo_view = None
        st.session_state.cpf_demo_result = None
        st.session_state.cpf_pipeline_run_count = 0

    if st.button(RUN_BUTTON, type="primary"):
        if st.session_state.cpf_demo_view is None:
            try:
                result, view = _run_public_fixture()
            except RuntimeError as error:
                st.error(str(error))
            else:
                st.session_state.cpf_demo_result = result
                st.session_state.cpf_demo_view = view
                st.session_state.cpf_pipeline_run_count += 1

    if st.session_state.cpf_demo_view is None:
        st.caption("No corpus result has been calculated. The synthetic fixture is read only after the button is clicked.")
    else:
        _render_result(st.session_state.cpf_demo_view)


if __name__ == "__main__":
    main()
