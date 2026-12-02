"""ACE-style playbook: itemized bullets with ids and helpful/harmful counters, changed by small deltas
(add / update / remove), never by rewriting the whole file. Near-duplicates merge instead of piling up."""
import json, os, datetime
from .text import jaccard

DEDUP = 0.7


def now():
    return datetime.date.today().isoformat()


def load(path):
    return json.load(open(path))["bullets"] if os.path.exists(path) else []


def save(path, bullets):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    json.dump({"version": 1, "bullets": bullets}, open(path, "w"), indent=2)


def _next_id(bullets):
    n = max([int(b["id"].split("-")[1]) for b in bullets] + [0]) + 1
    return "pb-%03d" % n


def apply_delta(bullets, delta):
    """delta = list of {op: add|update|remove, ...}. Returns (bullets, log)."""
    log = []
    by_id = {b["id"]: b for b in bullets}
    for d in delta:
        op = d.get("op")
        if op == "add":
            dup = next((b for b in bullets if b["section"] == d["section"] and jaccard(b["text"], d["text"]) >= DEDUP), None)
            if dup:
                dup["helpful"] += 1
                dup["updated"] = now()
                dup["evidence"] = sorted(set(dup["evidence"]) | set(d.get("evidence", [])))[:8]
                log.append("merged into %s (similar bullet exists)" % dup["id"])
            else:
                b = {"id": _next_id(bullets), "section": d["section"], "text": d["text"], "evidence": d.get("evidence", [])[:8],
                     "helpful": 0, "harmful": 0, "source": d.get("source", "agent"), "created": now(), "updated": now()}
                bullets.append(b)
                by_id[b["id"]] = b
                log.append("added %s" % b["id"])
        elif op == "update" and d.get("id") in by_id:
            by_id[d["id"]]["text"] = d["text"]
            by_id[d["id"]]["updated"] = now()
            log.append("updated %s" % d["id"])
        elif op == "remove" and d.get("id") in by_id:
            bullets.remove(by_id.pop(d["id"]))
            log.append("removed %s" % d["id"])
        else:
            log.append("skipped invalid op: %s" % json.dumps(d)[:80])
    return bullets, log


def learn(bullets, results):
    """results: rows with bullet_ids ('pb-001;pb-004'), metric, baseline. Credit or blame the bullets used."""
    by_id = {b["id"]: b for b in bullets}
    log = []
    for r in results:
        ids = [x.strip() for x in str(r.get("bullet_ids", "")).replace(",", ";").split(";") if x.strip()]
        try:
            metric, base = float(r["metric"]), max(float(r["baseline"]), 1.0)
        except (KeyError, ValueError):
            continue
        verdict = "helpful" if metric >= 1.2 * base else "harmful" if metric <= 0.6 * base else None
        for i in ids:
            if verdict and i in by_id:
                by_id[i][verdict] += 1
                by_id[i]["updated"] = now()
        log.append("%s: %.0f vs baseline %.0f -> %s" % (r.get("draft_id", "?"), metric, base, verdict or "neutral"))
    return bullets, log


def retire_candidates(bullets):
    return [b for b in bullets if b["harmful"] >= 3 and b["harmful"] > 2 * b["helpful"]]


def ranked(bullets):
    return sorted(bullets, key=lambda b: (-(b["helpful"] - b["harmful"]), b["section"], b["id"]))
