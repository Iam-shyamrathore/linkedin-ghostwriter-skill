"""Mechanical checks on the brain. Every message says how to fix it, so an agent can act on it unaided."""
import datetime, json, os, re
from . import playbook

SECTIONS = {"hooks", "structure", "format", "timing", "avoid", "voice", "topics"}


def _links(text):
    return re.findall(r"\]\(([^)#]+?)\)", text) + re.findall(r"`((?:skills|docs|data)/[^`\s]+)`", text)


def check(brain, stale_days=45):
    issues = []
    err = lambda m, fix: issues.append(("ERROR", m, fix))
    warn = lambda m, fix: issues.append(("WARN", m, fix))
    ag = os.path.join(brain, "AGENTS.md")
    if not os.path.exists(ag):
        err("AGENTS.md missing", "run `growth-book brain`")
    else:
        text = open(ag).read()
        n = text.count("\n") + 1
        if n > 100:
            err("AGENTS.md is %d lines (limit 100); it must stay a map" % n, "move detail into skills/*/references/ and link to it")
        for l in _links(text):
            if l.endswith("/") or "<" in l or "*" in l:
                continue
            if not os.path.exists(os.path.join(brain, l)) and "voice.md" not in l:
                err("AGENTS.md points to missing file %s" % l, "create it or remove the pointer")
    sk_root = os.path.join(brain, "skills")
    for name in (os.listdir(sk_root) if os.path.isdir(sk_root) else []):
        p = os.path.join(sk_root, name, "SKILL.md")
        if not os.path.exists(p):
            err("skills/%s has no SKILL.md" % name, "add SKILL.md with name and description frontmatter")
            continue
        t = open(p).read()
        m = re.match(r"---\n(.*?)\n---\n", t, re.S)
        if not m:
            err("%s has no YAML frontmatter" % p, "start the file with --- name/description ---")
            continue
        fm = dict(re.findall(r"^(\w+):\s*(.+)$", m.group(1), re.M))
        nm = fm.get("name", "")
        if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", nm) or len(nm) > 64 or nm != name:
            err("skill name '%s' invalid (a-z, 0-9, single hyphens, max 64, must equal folder name '%s')" % (nm, name), "rename the field or the folder")
        d = fm.get("description", "")
        if not d or len(d) > 1024:
            err("description empty or over 1024 chars (%d)" % len(d), "say what the skill does and when to use it, in 1 to 3 sentences")
        if t.count("\n") + 1 > 500:
            err("SKILL.md over 500 lines", "move detail into references/ one level deep")
        for l in _links(t):
            if "://" not in l and not os.path.exists(os.path.join(sk_root, name, l)):
                err("SKILL.md links to missing %s" % l, "create the reference file or fix the path")
    pb = os.path.join(brain, "data", "playbook.json")
    bullets = playbook.load(pb)
    if not bullets:
        err("playbook.json empty or missing", "run `growth-book brain`")
    ids = [b["id"] for b in bullets]
    if len(ids) != len(set(ids)):
        err("duplicate playbook ids", "remove duplicates with `growth-book curate`")
    for b in bullets:
        if b["section"] not in SECTIONS:
            err("bullet %s has unknown section '%s'" % (b["id"], b["section"]), "use one of: " + ", ".join(sorted(SECTIONS)))
        if not b["text"].strip():
            err("bullet %s is empty" % b["id"], "remove it")
    for b in playbook.retire_candidates(bullets):
        warn("bullet %s keeps failing (helpful %d, harmful %d)" % (b["id"], b["helpful"], b["harmful"]), "retire it: delta {op: remove, id: %s}" % b["id"])
    for f in ("graph.json", "corpus.jsonl"):
        if not os.path.exists(os.path.join(brain, "data", f)):
            err("data/%s missing" % f, "run `growth-book brain`")
    if bullets:
        newest = max(b["updated"] for b in bullets)
        age = (datetime.date.today() - datetime.date.fromisoformat(newest)).days
        if age > stale_days:
            warn("playbook not updated for %d days" % age, "re-run collect, rank, brain, then add results with `growth-book learn`")
    return issues
