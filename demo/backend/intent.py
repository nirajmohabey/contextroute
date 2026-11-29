# Generated from config.py by demo/tools/build_index.py.
def classify_query_intent(query: str) -> str:
    query_lower = query.lower()

    compliance_keywords = [
        "hipaa", "phi", "compliance", "permissions", "security", "privacy",
        "data protection", "encryption", "audit", "certification", "soc2",
        "gdpr", "ccpa", "regulatory", "legal", "policy",
    ]

    troubleshooting_keywords = [
        "error", "issue", "not working", "fix", "fails", "headset", "voice",
        "recognition", "troubleshoot", "problem", "bug", "broken", "failed",
        "crash", "slow", "lag", "timeout", "connection", "sync", "syncing",
    ]

    feature_keywords = [
        "what's new", "release", "v3", "version 3", "new feature", "update",
        "upgrade", "latest", "version", "changelog", "roadmap", "beta",
        "preview", "announcement", "launch", "coming soon",
    ]

    if any(kw in query_lower for kw in compliance_keywords):
        return "COMPLIANCE"
    if any(kw in query_lower for kw in troubleshooting_keywords):
        return "TROUBLESHOOTING"
    if any(kw in query_lower for kw in feature_keywords):
        return "FEATURE"
    return "GENERAL"
