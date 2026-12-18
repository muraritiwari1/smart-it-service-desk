# Examiner guide

## Start here

1. Confirm the top banner says **Demonstration environment** and the health line shows the D1 connection status.
2. Use each of the eight scenario buttons. They fill the request form; press **Analyze request** to submit.
3. Review the predicted label, confidence, priority reason, assigned team, retrieval matches and any duplicate candidates.
4. Open **Ticket dashboard** and **Recent audit events** to inspect persistent fictional records.
5. In **Password reset workflow**, request reset for fictional employee `E1001`. The request remains pending until you explicitly click **Approve & simulate** and confirm the prompt. Inspect the approval and audit status.
6. Review the evaluation metrics and the caveat that the held-out corpus is small and the displayed timing is not Cloudflare CPU time.

The duplicate scenario adds a synthetic VPN baseline if none exists, then prepares a similar report. It never silently merges incidents. The password-reset scenario fills the fictional ID and takes you to the separate reset form; approval stays a distinct human action.

## Scenario catalogue

| Scenario | Expected behavior |
|---|---|
| Okta login failure | Identity classification and safe sign-in guidance or ticket |
| MFA authentication failure | Identity classification; never request an OTP or bypass MFA |
| VPN connectivity failure | Network routing and VPN guidance |
| Software installation request | Workplace support classification and approval-oriented guidance |
| Laptop hardware issue | Desktop support classification |
| Duplicate incident | Candidate ID/score for human review; no automatic merge |
| Password reset request | Fictional employee check, pending approval and simulated completion |
| Unknown IT problem | `unknown`/manual triage and a ticket |

All records are fictional. Jira, Slack and Notion are unconfigured. Nothing in this demo contacts those services.
