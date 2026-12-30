# Generated from config.py by demo/tools/build_index.py.
import re


def classify_query_intent(query: str) -> str:
    """Name the topic of a query from whole words, with common endings such as "fixed" or "errors"."""

    def mentions(keywords):
        words = "|".join(re.escape(keyword) for keyword in keywords)
        return re.search(rf"\b(?:{words})(?:s|es|d|ed|ing|er|ly)?\b", query.lower().replace("\u2019", "'"))

    compliance_keywords = [
        "hipaa", "phi", "compliance", "permissions", "security", "privacy",
        "data protection", "encryption", "audit", "certification", "soc2",
        "gdpr", "ccpa", "regulatory", "legal", "policy", "policies",
    ]

    troubleshooting_keywords = [
        "error", "issue", "not working", "fix", "fails", "headset", "voice",
        "recognition", "troubleshoot", "problem", "bug", "broken", "failed",
        "crash", "slow", "lag", "laggy", "lagging", "timeout", "connection", "sync",
    ]

    feature_keywords = [
        "what's new", "release", "v3", "version 3", "new feature", "update",
        "upgrade", "latest", "version", "changelog", "roadmap", "beta",
        "preview", "announcement", "launch", "coming soon",
    ]

    if mentions(compliance_keywords):
        return "COMPLIANCE"
    if mentions(troubleshooting_keywords):
        return "TROUBLESHOOTING"
    if mentions(feature_keywords):
        return "FEATURE"
    return "GENERAL"
