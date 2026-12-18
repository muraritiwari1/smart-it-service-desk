"""Fictional demo directory, scenarios, and curated knowledge articles."""
from datetime import datetime, timezone
from uuid import uuid4

from engine.intelligence import analyze_request, tfidf_candidates

ARTICLES = [
    {"id":"kb-okta","title":"Troubleshoot Okta sign-in and account lockouts","category":"identity_access","symptoms":"Okta SSO login blocked, invalid credentials, locked account","body":"Confirm the correct organization sign-in URL and username. Check Okta system status, device time and browser session. For a locked account, follow the organization identity team recovery procedure; never collect a password in a ticket.","source_url":"https://help.okta.com/eu/en-us/content/topics/end-user/end-user-settings-v2.htm"},
    {"id":"kb-mfa","title":"Troubleshoot MFA verification","category":"identity_access","symptoms":"Authenticator push or one-time code rejected, new device","body":"Check device time and connectivity, confirm the expected account is selected, and try an enrolled alternate factor. If factors are unavailable, route to identity support for verified recovery; do not ask users to share codes.","source_url":"https://learn.microsoft.com/en-us/entra/identity/monitoring-health/howto-use-sign-in-diagnostics"},
    {"id":"kb-scim","title":"Triage SCIM user provisioning delays","category":"identity_access","symptoms":"Account or group missing after HR or directory change","body":"Check the identity provider provisioning job status, last run and sanitized error summary. Verify the target application mapping and whether the user is in scope. Escalate repeated failures to the identity administrator; do not manually provision privileged access without approval.","source_url":"https://help.okta.com/en-us/Content/Topics/Apps/apps-about-scim.htm"},
    {"id":"kb-workspace","title":"Google Workspace account access triage","category":"identity_access","symptoms":"Workspace user cannot access account, account status or recovery problem","body":"Verify the fictional directory identity and account status, then check the reported sign-in error and recovery options. Workspace account changes require an administrator with the appropriate privilege; route the request for authorized human handling.","source_url":"https://support.google.com/a/users/answer/33324"},
    {"id":"kb-lockout","title":"Investigate Active Directory and Entra account lockouts","category":"identity_access","symptoms":"Repeated password prompts, account locked, sign-in failure","body":"Record the approximate time, device and affected service. Check sign-in diagnostics and recent credential changes, then identify stale sessions or devices using old credentials. Never request or store the user's password; escalate recurring lockouts to identity support.","source_url":"https://learn.microsoft.com/en-us/entra/identity/domain-services/troubleshoot-account-lockout"},
    {"id":"kb-dns-dhcp","title":"Triage DNS and DHCP connectivity","category":"network","symptoms":"Name resolution fails, no network address, intermittent connectivity","body":"Check whether one or multiple services and users are affected. Compare access by hostname and known approved address, inspect device network configuration and lease state, then collect timestamps and sanitized resolver errors for network support. Avoid changing shared network settings during triage.","source_url":"https://learn.microsoft.com/en-us/windows-server/networking/dns/troubleshoot/troubleshoot-dns-client"},
    {"id":"kb-vpn","title":"Restore VPN connectivity","category":"network","symptoms":"VPN will not connect, remote access tunnel disconnects","body":"Confirm general internet access and the approved VPN profile, then restart the client and capture its non-secret error code. Check whether the incident affects one user or a wider group. Do not send passwords, recovery codes or private keys in the request.","source_url":"https://learn.microsoft.com/en-us/troubleshoot/windows-server/networking/troubleshoot-remote-access-vpn-and-aovpn-guidance"},
    {"id":"kb-jamf","title":"Triage Jamf Mac device enrollment","category":"endpoint","symptoms":"Mac enrollment profile fails, device not managed","body":"Confirm the device is assigned to the correct enrollment program and that network access to the management service is available. Record the displayed error and enrollment stage. Route certificate, assignment or profile failures to the endpoint management team.","source_url":"https://learn.jamf.com/r/en-US/jamf-pro-documentation-current/Device_Enrollment_for_Computers"},
    {"id":"kb-intune","title":"Triage Intune device enrollment","category":"endpoint","symptoms":"Windows or mobile enrollment blocked, compliance or Company Portal error","body":"Record the device platform, enrollment stage and exact non-sensitive error. Check supported enrollment method, device limits and reported compliance status with endpoint support. Do not remove management profiles or reset a device without approval.","source_url":"https://learn.microsoft.com/en-us/troubleshoot/mem/intune/device-enrollment/troubleshoot-device-enrollment-in-intune"},
    {"id":"kb-onboarding","title":"Onboarding and offboarding access checklist","category":"identity_access","symptoms":"New employee missing access, leaver access removal, role change","body":"Confirm the approved HR request, effective date, manager and required role groups. Grant only approved least-privilege access; for offboarding, route time-sensitive account and session actions to authorized identity/security staff. Keep a human approval and audit trail.","source_url":"https://csrc.nist.gov/pubs/sp/800/53/r5/upd1/final"},
    {"id":"kb-triage","title":"Service desk incident triage and prioritization","category":"unknown","symptoms":"Unknown issue, impact unclear, multiple users affected","body":"Capture service, observed symptoms, start time, affected people and business impact. Separate a confirmed incident from a request, check for a related open ticket and route uncertain or broad-impact cases to a human. Similarity matches are prompts for review, not automatic merges.","source_url":"https://wac-cdn.atlassian.com/dam/jcr%3Af79066c7-2877-4b1d-8779-bb0af946b59a/Atlassian-incident-management-handbook-.pdf?cdnVersion=2801"},
    {"id":"kb-reset","title":"Password reset request and approval safeguards","category":"identity_access","symptoms":"Forgotten password, account recovery request","body":"Verify the employee through an approved identity-proofing process, then require a separate authorized human approval and log both steps. This project only simulates the workflow: it never changes a password or contacts a real account.","source_url":"https://help.okta.com/eu/en-us/content/topics/end-user/end-user-settings-v2.htm"},
    {"id":"kb-install","title":"Request approved software installation","category":"software","symptoms":"Install application, software access or license request","body":"Include the application name, business reason, device and any required license. Workplace support checks the approved software catalogue and obtains any required authorization before installation.","source_url":"https://learn.microsoft.com/en-us/intune/user-help/apps/install-apps-windows"},
    {"id":"kb-laptop","title":"Report laptop and peripheral hardware faults","category":"hardware","symptoms":"Broken keyboard, screen, battery, dock or headset","body":"Describe the affected component, device asset label and impact. Do not open or repair a powered device. Desktop support can arrange assessment or replacement through the approved process.","source_url":"https://support.microsoft.com/en-gb/windows/hardware/input-devices/mouse-and-keyboard-problems-in-windows"},
]
EMPLOYEES = {
    "E1001":{"name":"Alex Morgan","email":"alex.morgan@example.test"},
    "E1002":{"name":"Sam Lee","email":"sam.lee@example.test"},
}
SCENARIOS = [
    ("Okta login failure", "Okta SSO sign in failed: account locked after repeated login attempts", "identity_access"),
    ("MFA authentication failure", "Authenticator MFA push and verification code rejected", "identity_access"),
    ("VPN connectivity failure", "VPN remote access tunnel cannot connect from home", "network"),
    ("Software installation request", "Please install the approved design application on my laptop", "software"),
    ("Laptop hardware issue", "Laptop hardware issue: keyboard is broken and keys do not work", "hardware"),
    ("Duplicate incident", "VPN remote access tunnel cannot connect from home", "network"),
    ("Password reset request", "Password reset request for forgotten account password", "identity_access"),
    ("Unknown IT problem", "A strange issue is affecting my workflow and I cannot identify the service", "unknown"),
]


class DemoService:
    """In-memory harness used only by local algorithm evaluation and tests."""
    def __init__(self):
        self.tickets, self.resets, self.audit = [], [], []

    def submit(self, title, description, metadata=None):
        result = analyze_request(description, self.tickets, metadata=metadata)
        result["article_candidates"] = tfidf_candidates(description, ARTICLES, 3, 0.14)
        result["article"] = result["article_candidates"][0] if result["article_candidates"] else None
        result["article_score"] = result["article"]["score"] if result["article"] else 0
        if result["action"] == "create_ticket" or result["priority"] in {"high", "critical"}:
            ticket = {"id":str(uuid4())[:8],"title":title,"description":description,**result,"status":"open","created_at":datetime.now(timezone.utc).isoformat()}
            self.tickets.insert(0, ticket)
            result["ticket"] = ticket
        self.audit.insert(0, {"event":"request_processed","details":title,"at":datetime.now(timezone.utc).isoformat()})
        return result

    def reset_request(self, employee_id):
        employee = EMPLOYEES.get(employee_id)
        if not employee: return {"error":"Employee not found in fictional demo directory"}
        created = datetime.now(timezone.utc).isoformat()
        request = {"id":str(uuid4())[:8],"employee_id":employee_id,"employee":employee,"status":"pending_approval","created_at":created}
        self.resets.insert(0, request)
        self.audit.insert(0, {"event":"password_reset_requested","details":request["id"],"at":created})
        return request

    def approve_reset(self, request_id, approver):
        request = next((row for row in self.resets if row["id"] == request_id), None)
        if not request: return {"error":"Reset request not found"}
        if request["status"] != "pending_approval": return {"error":"Request is not awaiting approval"}
        stamp = datetime.now(timezone.utc).isoformat()
        request.update(status="simulated_complete",approved_by=approver,simulated_at=stamp)
        self.audit.insert(0, {"event":"reset_simulated_after_approval","details":request_id,"approver":approver,"at":stamp})
        return request
