"""Voice fingerprint of the founder's own writing, so drafts can be checked for drift."""
import csv, json, re, statistics
from collections import Counter
from .mine import EMOJI, hook_of

CONTR = re.compile(r"\b\w+('t|'s|'m|'re|'ve|'ll|'d)\b", re.I)
FIRST = re.compile(r"\b(i|my|me|we|our|us)\b", re.I)


def split_posts(path):
    if path.endswith(".csv"):
        with open(path, newline="", encoding="utf-8") as f:
            return [r.get("text") or r.get("content") or "" for r in csv.DictReader(f)]
    raw = open(path, encoding="utf-8").read()
    return [p.strip() for p in re.split(r"\n-{3,}\n", raw) if p.strip()]


def _sentences(t):
    return [s for s in re.split(r"(?<=[.!?])\s+|\n+", t) if len(s.split()) >= 2]


def fingerprint(posts):
    sents = [len(s.split()) for p in posts for s in _sentences(p)] or [0]
    words = sum(len(p.split()) for p in posts) or 1
    lines = [l for p in posts for l in p.split("\n") if l.strip()] or ["x"]
    return {
        "n_posts": len(posts),
        "avg_sentence_words": round(statistics.mean(sents), 1),
        "sentence_words_stdev": round(statistics.pstdev(sents), 1),
        "contractions_per_100w": round(100 * sum(len(CONTR.findall(p)) for p in posts) / words, 1),
        "first_person_per_100w": round(100 * sum(len(FIRST.findall(p)) for p in posts) / words, 1),
        "question_share": round(sum(1 for p in posts if "?" in p) / len(posts), 2),
        "exclaim_per_post": round(sum(p.count("!") for p in posts) / len(posts), 2),
        "emoji_per_post": round(sum(len(EMOJI.findall(p)) for p in posts) / len(posts), 2),
        "short_line_share": round(sum(1 for l in lines if len(l.split()) <= 8) / len(lines), 2),
        "avg_post_words": round(words / len(posts)),
        "openers": [o for o, _ in Counter(" ".join(hook_of(p).split()[:2]).lower() for p in posts).most_common(8)],
    }


KEYS = ["avg_sentence_words", "contractions_per_100w", "first_person_per_100w", "emoji_per_post", "short_line_share", "avg_post_words"]


def drift(draft_fp, voice_fp):
    """Flag metrics where the draft sits outside 0.6x to 1.6x of the founder's own value."""
    out = []
    for k in KEYS:
        v, d = voice_fp[k], draft_fp[k]
        lo, hi = (v * 0.6, v * 1.6) if v else (0, 0.5)
        if not (lo - 0.05 <= d <= hi + 0.05):
            out.append({"metric": k, "voice": v, "draft": d,
                        "fix": "Rewrite to land near %s (your own posts average %s)." % (k.replace("_", " "), v)})
    return out


def render(fp):
    return ("# Voice fingerprint\n\nBuilt from %d of the founder's own posts. Drafts are checked against it by `growth-book review --voice`.\n\n" % fp["n_posts"]
            + "\n".join("- %s: %s" % (k.replace("_", " "), v) for k, v in fp.items() if k not in ("n_posts", "openers"))
            + "\n- usual openers: " + ", ".join(fp["openers"]) + "\n")
