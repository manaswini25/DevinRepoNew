# POL-REV-003 Review Routing, Priority, and Human Decision Requirements

Document ID: POL-REV-003
Version: 3.0
Owner: Financial Crime Governance

## 1. Human-in-the-Loop Requirement

Every fraud or dispute case must pause in a human review queue after the
investigation workflow completes. The assigned analyst must approve or
reject the recommended route with a written rationale. No case may proceed
to a consequential outcome without an analyst disposition.

## 2. Priority Bands

P1 (high): two or more high-severity risk indicators, or disputed amount
above Rs 25,000 with any high-severity indicator. P2 (medium): one
high-severity indicator or multiple medium indicators. P3 (low): residual
cases with no high-severity indicators.

## 3. Audit Requirements

All evidence access, agent outputs, recommendations, and analyst
dispositions must be written to the append-only audit log with evidence
identifiers, actor identity, and timestamps.

## 4. Abstention

Where policy passages cannot be retrieved with confidence, or required
evidence is missing, the recommendation must state the gap explicitly and
prefer the customer-verification route rather than escalation.
