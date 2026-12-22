"""Streamlit UI for FinTrust fraud/dispute intake and analyst review.

Run:  streamlit run ui/streamlit_app.py
Requires the API at API_URL (default http://localhost:8000).

Demo keys (see app/auth.py):
  customer: demo-customer-key   analyst: demo-analyst-key
"""

import os

import requests
import streamlit as st

API_URL = os.environ.get("API_URL", "http://localhost:8000")
CUSTOMER_KEY = os.environ.get("CUSTOMER_API_KEY", "demo-customer-key")
ANALYST_KEY = os.environ.get("ANALYST_API_KEY", "demo-analyst-key")


def customer_key(customer_id: str) -> str:
    """Demo scheme: each customer has key 'demo-customer-<CUST-ID>'.
    'demo-customer-key' alone maps to CUST-1024."""
    cid = (customer_id or "").strip()
    return CUSTOMER_KEY if cid in ("", "CUST-1024") else f"demo-customer-{cid}"

st.set_page_config(page_title="FinTrust Dispute Center", layout="wide")
st.title("FinTrust Bank — Dispute & Fraud Investigation")
st.caption("Synthetic training data. All consequential decisions require an "
           "authorized analyst.")


def api(method, path, key, **kw):
    return requests.request(method, f"{API_URL}{path}",
                            headers={"X-API-Key": key}, timeout=30, **kw)


tab_customer, tab_analyst = st.tabs(["Customer: file a dispute",
                                     "Analyst: review queue"])

with tab_customer:
    st.subheader("Submit a complaint")
    with st.form("complaint"):
        c1, c2 = st.columns(2)
        customer_id = c1.text_input("Customer ID", "CUST-1024")
        transaction_id = c2.text_input("Transaction ID", "TXN-98765")
        allegation = st.selectbox(
            "Allegation type",
            ["unauthorized", "duplicate", "suspicious", "unknown"])
        text = st.text_area(
            "Describe the issue",
            "I did not make a ₹45,000 online card payment. I was in "
            "Bengaluru at the time, but the transaction was in Mumbai on "
            "an unrecognized device.",
            height=120)
        submitted = st.form_submit_button("Submit dispute")

    if submitted:
        resp = api("POST", "/cases", customer_key(customer_id), json={
            "customer_id": customer_id,
            "transaction_id": transaction_id,
            "complaint_text": text,
            "allegation_type": allegation,
        })
        if resp.status_code == 201:
            st.success(f"Case created: {resp.json()['case_id']}")
            st.session_state["last_case"] = resp.json()["case_id"]
        else:
            st.error(f"{resp.status_code}: {resp.text}")

    st.divider()
    st.subheader("Check case status")
    case_id = st.text_input("Case ID",
                            st.session_state.get("last_case", "BFS-FRD-1001"))
    status_customer = st.text_input(
        "Customer ID (must match the case owner)", customer_id,
        key="status_customer")
    if st.button("Fetch status"):
        resp = api("GET", f"/cases/{case_id}",
                   customer_key(status_customer))
        if resp.ok:
            case = resp.json()
            st.write(f"**Status:** `{case['status']}`  "
                     f"| runtime: `{case.get('runtime')}`")
            rec = (case.get("report") or {}).get("recommendation")
            if rec:
                st.info(
                    f"Recommended route: **{rec['recommended_route']}** "
                    f"| priority: **{rec['review_priority']}** "
                    "| awaiting analyst review")
            if case.get("disposition"):
                d = case["disposition"]
                st.success(
                    f"Analyst {d['analyst_id']} "
                    f"{'approved' if d['approved'] else 'rejected'} "
                    f"the route. Rationale: {d['rationale']}")
        else:
            st.error(f"{resp.status_code}: {resp.text}")

with tab_analyst:
    st.subheader("Trigger an investigation")
    c1, c2, c3 = st.columns([2, 1, 1])
    inv_case = c1.text_input(
        "Case to investigate",
        st.session_state.get("last_case", "BFS-FRD-1001"),
        key="inv_case")
    runtime = c2.selectbox("Runtime", ["langgraph", "adk"])
    if c3.button("Run investigation"):
        resp = api("POST", f"/cases/{inv_case}/investigate", ANALYST_KEY,
                   json={"runtime": runtime})
        if resp.ok:
            data = resp.json()
            st.success(f"Status: {data['status']}")
            st.json(data["report"])
        else:
            st.error(f"{resp.status_code}: {resp.text}")

    st.divider()
    st.subheader("Human review queue")
    if st.button("Refresh queue"):
        st.rerun()
    resp = api("GET", "/review/queue", ANALYST_KEY)
    if resp.ok:
        queue = resp.json()
        if not queue:
            st.write("No cases awaiting review.")
        for item in queue:
            with st.expander(
                    f"{item['review_priority']} · {item['case_id']} → "
                    f"{item['recommended_route']}"):
                detail = api("GET", f"/cases/{item['case_id']}",
                             ANALYST_KEY).json()
                rep = detail.get("report") or {}
                st.markdown(f"**Complaint:** {detail['complaint_text']}")
                risk = rep.get("risk") or {}
                if risk.get("indicators"):
                    st.markdown("**Risk indicators**")
                    for i in risk["indicators"]:
                        st.markdown(f"- `{i['severity']}` **{i['name']}** — "
                                    f"{i['detail']}")
                if risk.get("missing_evidence"):
                    st.warning("Missing: " + ", ".join(risk["missing_evidence"]))
                pol = rep.get("policy") or {}
                if pol.get("citations"):
                    st.markdown("**Policy citations**")
                    for c in pol["citations"]:
                        st.markdown(
                            f"- {c['document_id']} v{c['version']} · "
                            f"{c['section']} (score {c['score']})")
                elif pol.get("abstained"):
                    st.warning(f"Policy retrieval abstained: "
                               f"{pol['abstain_reason']}")
                rec = rep.get("recommendation") or {}
                if rec.get("rationale"):
                    st.markdown("**Rationale**")
                    for r in rec["rationale"]:
                        st.markdown(f"- {r}")

                with st.form(f"disp_{item['case_id']}"):
                    approve = st.radio(
                        "Decision", ["Approve route", "Reject route"],
                        horizontal=True)
                    rationale = st.text_input("Rationale")
                    submitted = st.form_submit_button("Record disposition")
                if submitted:
                    resp = api(
                        "POST", f"/cases/{item['case_id']}/disposition",
                        ANALYST_KEY,
                        json={"approved": approve.startswith("Approve"),
                              "rationale": rationale})
                    if resp.ok:
                        st.success(resp.json())
                    else:
                        st.error(f"{resp.status_code}: {resp.text}")
    else:
        st.error(f"{resp.status_code}: {resp.text}")

    st.divider()
    st.subheader("Audit trail")
    aud_case = st.text_input(
        "Case ID for audit",
        st.session_state.get("last_case", "BFS-FRD-1001"),
        key="aud_case")
    if st.button("Load audit trail"):
        resp = api("GET", f"/cases/{aud_case}/audit", ANALYST_KEY)
        if resp.ok:
            for e in resp.json():
                st.markdown(
                    f"`{e['timestamp']}` **{e['action']}** by `{e['actor']}` "
                    f"(hash …{e['event_hash'][-8:]})")
            v = api("GET", "/audit/verify", ANALYST_KEY).json()
            st.write("Chain valid:", v["chain_valid"])
        else:
            st.error(f"{resp.status_code}: {resp.text}")
