"""Select a short, verbatim evidence span from a ranked support passage."""
import re


def extract_answer(results: list[dict]) -> dict | None:
    """Prefer a substantive passage over a heading or a cross-reference."""
    for rank, result in enumerate(results, start=1):
        text = result["text"]
        # Skip leading section labels, headings and blank lines. The returned span
        # remains an exact substring for clients that verify it against the citation.
        body = re.sub(r"\A(?:[ \t]*(?:\[Section:[^\n]*\]|#{1,6}[ \t]+[^\n]*|[ \t]*)\r?\n)+", "", text)
        if not body.strip() or body.lstrip().startswith(("#", "[Section:")):
            continue
        body = body.strip()
        if len(re.findall(r"\w+", body)) < 4:
            continue
        if len(body) > 480:
            end = max(body.rfind("\n", 160, 480), body.rfind(". ", 160, 480) + 1)
            if end < 160:
                end = body.rfind(" ", 0, 480)
            body = body[:end if end > 0 else 480].rstrip()
        return {
            "text": body, "citation_id": result["chunk_id"], "file": result["file"],
            "type": result["type"], "rank": rank,
        }
    return None
