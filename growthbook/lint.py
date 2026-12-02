"""Cheap AI-tell detector for drafts. Not a detector of AI text, a checklist of phrases readers flag."""
import re

RULES = [
    (r"[—–]", "em/en dash (very common AI tell)"),
    (r"\b(it'?s|this is|that'?s) not (just )?[^.\n]{1,50}[,.;]? (it'?s|but)\b", "'it's not X, it's Y' construction"),
    (r"\bnot (just|only) [^.\n]{1,40}[,;] but\b", "'not just X, but Y'"),
    (r"\b(delve|tapestry|landscape|unlock|leverage|game-?changer|ever-evolving|in today'?s|navigate the)\b", "stock AI vocabulary"),
    (r"\b(let'?s dive in|here'?s the thing|buckle up|read that again|game changer)\b", "filler hook phrase"),
    (r"(?i)^\s*(in conclusion|to summarize|in summary)\b", "essay-style closer"),
    (r"(\U0001F680|\U0001F4A1|✨|\U0001F525){1}", "stock emoji (rocket, bulb, sparkles, fire)"),
]


def review(text):
    issues = []
    for pat, why in RULES:
        for m in re.finditer(pat, text, re.I | re.M):
            line = text.count("\n", 0, m.start()) + 1
            issues.append({"line": line, "found": m.group(0).strip()[:50], "why": why})
    tags = re.findall(r"#\w+", text)
    if len(tags) > 3:
        issues.append({"line": 0, "found": " ".join(tags[:5]), "why": "more than 3 hashtags"})
    para = [p for p in text.split("\n\n") if p.strip()]
    if len(para) > 3 and all(len(p.split("\n")) == 1 and len(p.split()) < 14 for p in para):
        issues.append({"line": 0, "found": "%d one-line paragraphs" % len(para), "why": "every paragraph is one short line (reads templated)"})
    first = text.strip().split("\n")[0] if text.strip() else ""
    if len(first.split()) > 25:
        issues.append({"line": 1, "found": first[:50] + "...", "why": "hook longer than 25 words; LinkedIn cuts it at ~2 lines"})
    return issues
