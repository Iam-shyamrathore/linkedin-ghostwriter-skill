"""Rank posts and keep the top slice. Blends global rank with each author's own rank, so one
huge account cannot drown out the small founder whose posts over-performed for their size."""
from .normalize import score


def _pct_ranks(values):
    order = sorted(range(len(values)), key=lambda i: values[i])
    n = max(len(values) - 1, 1)
    out = [0.0] * len(values)
    for rank, i in enumerate(order):
        out[i] = rank / n
    return out


def rank(rows, keep=0.30, mode="blend"):
    for r in rows:
        r["score"] = score(r)
    g = _pct_ranks([r["score"] for r in rows])
    by_author = {}
    for i, r in enumerate(rows):
        by_author.setdefault(r["author"], []).append(i)
    a = [0.0] * len(rows)
    for idxs in by_author.values():
        for i, p in zip(idxs, _pct_ranks([rows[i]["score"] for i in idxs])):
            a[i] = p
    for i, r in enumerate(rows):
        r["rank_score"] = {"global": g[i], "author": a[i]}.get(mode, 0.5 * g[i] + 0.5 * a[i])
    rows = sorted(rows, key=lambda r: (-r["rank_score"], -r["score"]))
    k = max(1, int(round(len(rows) * keep)))
    return rows[:k], rows[k:]
