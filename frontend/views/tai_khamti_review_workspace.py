"""Standalone Streamlit workspace for human review of Tai Khamti records.

Add this as a new view/page. It uses the Stage 5 workflow module and never
edits the source phrasebook or FAISS index.
"""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

import streamlit as st

try:
    from data.tai_khamti import tai_khamti_review_workflow as review
except ImportError:  # Supports direct execution from some Streamlit launch paths.
    import sys
    ROOT = Path(__file__).resolve().parents[2]
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from data.tai_khamti import tai_khamti_review_workflow as review

STATUS_OPTIONS = {
    "meaning_status": ["pending", "verified", "corrected", "rejected"],
    "script_status": ["pending", "verified", "corrected", "rejected"],
    "romanization_status": ["pending", "verified", "corrected", "rejected"],
    "variety_status": ["pending", "confirmed", "rejected"],
    "native_speaker_status": ["pending", "approved", "rejected"],
    "rights_status": ["unknown", "permission_required", "approved_noncommercial", "approved_commercial", "prohibited"],
    "consent_status": ["not_assessed", "granted", "not_required", "denied"],
    "community_approval_status": ["pending", "approved", "rejected"],
}


def _load_workflow() -> dict:
    if not review.WORKFLOW.exists():
        st.error("Stage 5 review workflow was not found. Initialize it from the project root first:")
        st.code("python -m data.tai_khamti.tai_khamti_review_workflow init", language="powershell")
        st.stop()
    return review.read_json(review.WORKFLOW)


def _index_for(options: list[str], current: str) -> int:
    return options.index(current) if current in options else 0


def render() -> None:
    st.title("Tai Khamti — Native-Speaker Review Workspace")
    st.caption("Stage 6 · Human review only · No automatic RAG or FAISS updates")
    workflow = _load_workflow()
    records = workflow.get("records", [])
    if not records:
        st.warning("The review workflow contains no records.")
        return

    counts: dict[str, int] = {}
    for record in records:
        status = record.get("publication_status", "unknown")
        counts[status] = counts.get(status, 0) + 1
    c1, c2, c3 = st.columns(3)
    c1.metric("Total records", len(records))
    c2.metric("Pending review", counts.get("pending_review_not_for_rag", 0))
    c3.metric("Approved records", sum(v for k, v in counts.items() if k.startswith("approved_")))

    with st.expander("Publication safeguards", expanded=True):
        st.info("A record remains blocked until meaning, script, named Romanization, variety, native-speaker approval, source rights, consent, and community approval all pass. Commercial rights are a separate requirement.")
        st.warning("Do not enter guessed words or translations. Record evidence and reviewer qualifications. This interface does not independently verify claims.")

    search = st.text_input("Search records", placeholder="Review ID, English gloss, candidate script, or category")
    statuses = ["All", *sorted(counts)]
    selected_status = st.selectbox("Publication status", statuses)
    filtered = []
    needle = search.casefold().strip()
    for record in records:
        if selected_status != "All" and record.get("publication_status") != selected_status:
            continue
        searchable = " ".join(str(record.get(k) or "") for k in ("review_id", "english_source", "native_script_candidate", "romanization_candidate", "category")).casefold()
        if needle and needle not in searchable:
            continue
        filtered.append(record)
    st.caption(f"Showing {len(filtered)} of {len(records)} records")
    if not filtered:
        st.info("No records match these filters.")
        return

    labels = [f"{r['review_id']} · {r.get('english_source') or 'No English gloss'}" for r in filtered]
    selected_label = st.selectbox("Select a record to review", labels)
    record = filtered[labels.index(selected_label)]
    st.subheader(f"Record: {record['review_id']}")
    left, right = st.columns(2)
    with left:
        st.markdown("**Original source snapshot**")
        st.write({k: record.get("source_snapshot", {}).get(k) for k in ("english_source", "native_script_candidate", "romanization_candidate", "category", "legacy_record_id")})
    with right:
        st.markdown("**Current review state**")
        st.write({k: record.get(k) for k in ("publication_status", "publication_blockers", "commercial_use_allowed")})

    with st.form(f"review_form_{record['review_id']}"):
        st.markdown("#### Reviewed content")
        reviewer_id = st.text_input("Reviewer ID / code", key=f"reviewer_{record['review_id']}")
        reviewer_role = st.text_input("Reviewer qualification / role", key=f"role_{record['review_id']}", placeholder="e.g. native speaker, language researcher")
        reviewed_at = st.date_input("Review date")
        english = st.text_input("Reviewed English meaning", value=record.get("reviewed_english_gloss") or record.get("english_source") or "")
        native = st.text_input("Reviewed Tai Khamti script", value=record.get("reviewed_native_script") or record.get("native_script_candidate") or "")
        roman = st.text_input("Reviewed Romanization", value=record.get("reviewed_romanization") or record.get("romanization_candidate") or "")
        roman_system = st.text_input("Named Romanization system", value=record.get("romanization_system") or "")
        variety = st.text_input("Specific variety / locality", value=record.get("variety") or "")

        st.markdown("#### Independent review gates")
        chosen = {}
        cols = st.columns(2)
        for i, (field, options) in enumerate(STATUS_OPTIONS.items()):
            with cols[i % 2]:
                chosen[field] = st.selectbox(field.replace("_", " ").title(), options, index=_index_for(options, record.get(field, options[0])), key=f"{field}_{record['review_id']}")
        st.markdown("#### Evidence and notes")
        rights_evidence = st.text_area("Source rights evidence / permission reference", value=record.get("rights_evidence") or "")
        consent_evidence = st.text_area("Speaker consent evidence / documented exemption", value=record.get("consent_evidence") or "")
        community_evidence = st.text_area("Community approval evidence", value=record.get("community_approval_evidence") or "")
        notes = st.text_area("Reviewer notes / correction rationale")
        submitted = st.form_submit_button("Save review submission", type="primary")

    if submitted:
        submission = {
            "review_id": record["review_id"],
            "reviewer": {"reviewer_id": reviewer_id.strip(), "role_or_qualification": reviewer_role.strip(), "reviewed_at": reviewed_at.isoformat()},
            "reviewed_english_gloss": english,
            "reviewed_native_script": native,
            "reviewed_romanization": roman,
            "romanization_system": roman_system,
            "variety": variety,
            **chosen,
            "rights_evidence": rights_evidence,
            "consent_evidence": consent_evidence,
            "community_approval_evidence": community_evidence,
            "review_notes": notes,
        }
        try:
            with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".json", delete=False) as handle:
                json.dump(submission, handle, ensure_ascii=False, indent=2)
                temp_path = Path(handle.name)
            try:
                result = review.apply_submission(temp_path)
            finally:
                temp_path.unlink(missing_ok=True)
            st.success(f"Saved {record['review_id']}. Publication status: {result['publication_status']}")
            if result["publication_blockers"]:
                st.warning("Still blocked by: " + ", ".join(result["publication_blockers"]))
            else:
                st.success("All workflow gates passed. Review the evidence independently before using the record.")
            st.rerun()
        except Exception as exc:
            st.error(f"Review was not saved: {exc}")

    st.divider()
    st.subheader("Workflow health")
    col_a, col_b = st.columns(2)
    if col_a.button("Validate workflow"):
        result = review.validate_workflow()
        (st.success if result["status"] == "passed" else st.error)(result)
    if col_b.button("Refresh summary"):
        current = review.read_json(review.WORKFLOW)
        summary: dict[str, int] = {}
        for item in current.get("records", []):
            key = item.get("publication_status", "unknown")
            summary[key] = summary.get(key, 0) + 1
        st.json({"record_count": len(current.get("records", [])), "publication_status_counts": summary})

    st.caption("The workspace never modifies the original phrasebook, Stage 4 review queue, or FAISS index. Approved export remains a separate CLI action.")


if __name__ == "__main__":
    render()
