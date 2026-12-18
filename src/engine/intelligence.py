"""Small, explainable request intelligence designed for a 10 ms Worker budget."""
from collections import Counter, defaultdict
import math
import re

TOKEN_RE = re.compile(r"[a-z0-9]+")
STOP_WORDS = {"a", "an", "and", "are", "after", "for", "from", "i", "in", "is", "it", "my", "of", "on", "or", "the", "to", "with", "please", "issue", "problem", "request", "failure", "cannot", "can't", "unable"}


def tokenize(text):
    return [word for word in TOKEN_RE.findall((text or "").lower()) if word not in STOP_WORDS]


class MultinomialNaiveBayes:
    """Multinomial NB with a normalized posterior and explicit abstention."""
    def __init__(self):
        self.docs = Counter()
        self.words = defaultdict(Counter)
        self.vocab = set()

    def fit(self, examples):
        for text, label in examples:
            terms = tokenize(text)
            if not terms or not isinstance(label, str) or not label:
                continue
            self.docs[label] += 1
            self.words[label].update(terms)
            self.vocab.update(terms)
        return self

    def predict_proba(self, text):
        terms = tokenize(text)
        if not self.docs or not terms or not (set(terms) & self.vocab):
            return {}
        total_docs, vocab_size = sum(self.docs.values()), max(1, len(self.vocab))
        logs = {}
        for label, count in self.docs.items():
            denom = sum(self.words[label].values()) + vocab_size
            logs[label] = math.log(count / total_docs) + sum(
                math.log((self.words[label][term] + 1) / denom)
                for term in terms
            )
        peak = max(logs.values())
        weights = {label: math.exp(value - peak) for label, value in logs.items()}
        total = sum(weights.values())
        return {label: weight / total for label, weight in weights.items()}

    def predict_with_confidence(self, text):
        probabilities = self.predict_proba(text)
        if not probabilities:
            return "unknown", 0.0, {}
        label = max(probabilities, key=probabilities.get)
        return label, probabilities[label], probabilities

    def predict(self, text, threshold=0.36):
        label, confidence, _ = self.predict_with_confidence(text)
        return label if confidence >= threshold else "unknown"


def jaccard(a, b):
    left, right = set(tokenize(a)), set(tokenize(b))
    return len(left & right) / len(left | right) if left | right else 1.0


def _article_text(doc):
    keywords = str(doc.get("keywords", "")).split("source_url=", 1)[0]
    return " ".join([str(doc.get(key, "")) for key in ("title", "category", "symptoms", "body")] + [keywords])


def tfidf_rank(query, documents):
    """Return (document, cosine score) pairs sorted by lightweight TF-IDF."""
    query_terms = tokenize(query)
    tokenized = [tokenize(_article_text(doc)) for doc in documents]
    n = max(1, len(tokenized))
    df = Counter(term for terms in tokenized for term in set(terms))

    def vector(terms):
        counts = Counter(terms)
        return {term: (1 + math.log(counts[term])) * (math.log((n + 1) / (df[term] + 1)) + 1) for term in set(terms)}

    qv = vector(query_terms)
    qnorm = math.sqrt(sum(value * value for value in qv.values())) or 1
    ranked = []
    for doc, terms in zip(documents, tokenized):
        dv = vector(terms)
        dnorm = math.sqrt(sum(value * value for value in dv.values())) or 1
        score = sum(qv.get(term, 0) * dv.get(term, 0) for term in qv) / qnorm / dnorm
        ranked.append((doc, score))
    return sorted(ranked, key=lambda item: item[1], reverse=True)


def tfidf_candidates(query, documents, k=3, threshold=0.14):
    """Explain ranked results with matched terms and a bounded score floor."""
    query_terms = set(tokenize(query))
    output = []
    for article, score in tfidf_rank(query, documents):
        if score < threshold:
            continue
        matched = sorted(query_terms & set(tokenize(_article_text(article))))
        output.append({key:article.get(key, "") for key in ("id", "title", "category", "source_url") if key in article} | {"score":round(score, 4), "matched_terms":matched,
                       "reason":"Matched request terms: " + ", ".join(matched[:8])})
        if len(output) >= max(1, min(int(k), 5)):
            break
    return output


CATEGORIES = {
    "identity_access": [
        "Okta SSO sign in locked account invalid password",
        "MFA authenticator code push verification enrollment",
        "SCIM provisioning user group synchronization identity",
        "Google Workspace account access sign in recovery",
        "password reset account unlock login credential",
        "employee onboarding offboarding access permissions",
        "directory lifecycle role provisioning deprovision group membership",
        "enterprise collaboration mailbox service authorization change",
        "one time verification factor identity proofing device registration",
        "credential expiration repeated authentication account suspension",
    ],
    "network": [
        "VPN remote access tunnel client connection disconnect",
        "DNS name resolution DHCP address network connectivity",
        "internet WiFi LAN cannot connect network outage",
        "resolver lookup hostname nameserver address allocation IP configuration",
        "wireless adapter lease subnet gateway packet loss",
        "remote connection encrypted tunnel intermittent route",
    ],
    "endpoint": [
        "Jamf macOS enrollment management profile device assignment",
        "Intune Windows device enrollment compliance Company Portal",
        "managed endpoint enrollment profile certificate configuration",
        "mobile device management registration policy compliance status",
    ],
    "software": [
        "install approved application software license Company Portal",
        "Jamf enrollment macOS device management profile",
        "endpoint managed catalog deployment approved package license application",
        "device policy enrollment compliance status management profile",
        "corporate workstation software deployment access license",
    ],
    "hardware": [
        "laptop keyboard screen battery hardware broken damaged",
        "computer dock monitor headset device repair",
        "portable workstation liquid spill LCD panel physical damage",
        "peripheral switches input device malfunction repair",
    ],
    "security": [
        "phishing suspicious email malware security incident compromised",
        "lost stolen device data exposure security report",
        "social engineering credential theft malicious attachment incident response",
        "ransomware encryption indicator anomalous executable containment alert",
    ],
    "unknown": [
        "miscellaneous ambiguous workflow service not recognized",
        "unclassified request unclear symptoms manual triage",
    ],
}
TRAINING = [(phrase, category) for category, phrases in CATEGORIES.items() for phrase in phrases]
CLASSIFIER = MultinomialNaiveBayes().fit(TRAINING)
TECHNICIANS = {
    "identity_access": "Identity Support", "network": "Network Support",
    "endpoint": "Endpoint Management", "software": "Workplace Support", "hardware": "Desktop Support",
    "security": "Security Operations", "unknown": "Service Desk",
}


def analyze_request(text, existing=(), threshold=0.48, metadata=None):
    """Classify, prioritize, find possible duplicates and explain the decision.

    Risky requests always become tickets; the engine never performs account actions.
    """
    metadata = metadata or {}
    predicted, confidence, probabilities = CLASSIFIER.predict_with_confidence(text)
    category = predicted if confidence >= threshold else "unknown"
    words = set(tokenize(text))
    affected = metadata.get("affected_users", 1)
    critical = metadata.get("service_criticality", "standard")
    explicit = {str(metadata.get("impact", "")).lower(), str(metadata.get("urgency", "")).lower()}
    security = category == "security" or bool(words & {"phishing", "malware", "breached", "compromised", "stolen", "exposed", "ransom", "ransomware", "suspicious", "unauthorized", "unexpected"})
    outage = bool(words & {"outage", "everyone", "widespread", "production"}) or (isinstance(affected, int) and affected >= 25)
    if security or (outage and (critical == "critical" or "critical" in explicit)):
        priority, priority_reason = "critical", "Security risk or critical-service outage requires prompt human triage."
    elif "critical" in explicit:
        priority, priority_reason = "critical", "The requester marked impact or urgency as critical."
    elif outage or "high" in explicit or "urgent" in explicit:
        priority, priority_reason = "high", "Broad impact or explicitly high urgency."
    elif category == "unknown":
        priority, priority_reason = "medium", "Classification confidence is low; service desk review is needed."
    else:
        priority, priority_reason = "medium", "Standard individual request; no elevated impact was supplied."

    candidates = sorted(
        ((ticket, jaccard(text, ticket.get("description", ""))) for ticket in existing if ticket.get("status", "open") == "open"),
        key=lambda item: item[1], reverse=True,
    )[:3]
    duplicates = [{"id": row.get("id"), "score": round(score, 3)} for row, score in candidates if score >= 0.42]
    duplicate = duplicates[0] if duplicates else None
    sensitive_identity = bool(words & {"password", "reset", "unlock", "recovery", "privileged", "admin", "permission", "grant", "revoke", "entitlement"})
    risky = security or outage or category == "unknown" or sensitive_identity or priority in {"high", "critical"}
    action = "create_ticket" if risky else "suggest_solution"
    if duplicate:
        action = "create_ticket"  # preserve an auditable record; never auto-merge or discard.
    return {
        "category": category, "predicted_category": predicted,
        "confidence": round(confidence, 4),
        "probabilities": {key: round(value, 4) for key, value in sorted(probabilities.items())},
        "priority": priority, "priority_reason": priority_reason,
        "assignee": TECHNICIANS.get(category, TECHNICIANS["unknown"]),
        "duplicate_of": duplicate["id"] if duplicate else None,
        "duplicate_score": duplicate["score"] if duplicate else 0,
        "duplicate_candidates": duplicates,
        "action": action,
        "decision_reason": "Potential duplicate flagged for human review." if duplicate else (
            "Risk or low-confidence request requires human service desk handling." if action == "create_ticket" else
            "Confident low-risk classification may be offered self-service guidance."
        ),
    }
