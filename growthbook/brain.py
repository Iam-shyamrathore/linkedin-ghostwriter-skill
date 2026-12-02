"""Build the agent brain: a docs tree an agent navigates (map first, details on demand), a retrieval corpus,
a knowledge graph, an ACE-style playbook and a spec-valid SKILL.md. Layout follows harness-engineering practice:
short AGENTS.md as table of contents, details one level down, mechanical checks in `doctor`."""
import json, os, re
from collections import Counter
from .mine import HOOKS, STRUCT, hook_of
from .text import keywords, tokens
from . import playbook, __version__

SKILL = "linkedin-ghostwriter"
ALL = {**HOOKS, **STRUCT}


def tag(r):
    h, t = hook_of(r["text"]), r["text"]
    return [n for n, fn in ALL.items() if fn(h, t)]


def build_corpus(top, rest, topics):
    rows = []
    for r in top:
        tk = set(tokens(r["text"]))
        rows.append({"id": r["id"], "author": r["author"], "url": r["url"], "score": int(float(r.get("score", 0))),
                     "kind": r["kind"], "date": r["date"], "hook": hook_of(r["text"]), "text": r["text"],
                     "patterns": tag(r), "topics": [t for t in topics if all(w in tk for w in t.split())][:3]})
    return rows


def build_graph(corpus, analysis):
    nodes, edges = {}, []

    def node(i, typ, label, w=1):
        n = nodes.setdefault(i, {"id": i, "type": typ, "label": label, "weight": 0})
        n["weight"] += w
    pc, tc, pt = Counter(), Counter(), Counter()
    pair = Counter()
    for r in corpus:
        node("post:" + r["id"], "post", r["hook"][:70], r["score"])
        node("author:" + r["author"], "author", r["author"], 1)
        edges.append({"src": "author:" + r["author"], "dst": "post:" + r["id"], "rel": "wrote", "weight": 1})
        node("format:" + r["kind"], "format", r["kind"])
        edges.append({"src": "post:" + r["id"], "dst": "format:" + r["kind"], "rel": "has_format", "weight": 1})
        for p in r["patterns"]:
            node("pattern:" + p, "pattern", p)
            edges.append({"src": "post:" + r["id"], "dst": "pattern:" + p, "rel": "uses", "weight": 1})
            pc[p] += 1
        for t in r["topics"]:
            node("topic:" + t, "topic", t)
            edges.append({"src": "post:" + r["id"], "dst": "topic:" + t, "rel": "about", "weight": 1})
            tc[t] += 1
            for p in r["patterns"]:
                pt[(t, p)] += 1
        for i, a in enumerate(sorted(r["patterns"])):
            for b in sorted(r["patterns"])[i + 1:]:
                pair[(a, b)] += 1
    n = max(len(corpus), 1)
    for (a, b), c in pair.items():  # patterns that travel together
        lift = c * n / (pc[a] * pc[b])
        if c >= 3 and lift >= 1.3:
            edges.append({"src": "pattern:" + a, "dst": "pattern:" + b, "rel": "pairs_with", "weight": round(lift, 2)})
    for (t, p), c in pt.items():  # which hook shapes carry which topics
        lift = c * n / (tc[t] * pc[p])
        if c >= 3 and lift >= 1.3:
            edges.append({"src": "topic:" + t, "dst": "pattern:" + p, "rel": "works_with", "weight": round(lift, 2)})
    return {"nodes": list(nodes.values()), "edges": edges}


def mermaid(graph, limit=24):
    keep = sorted([e for e in graph["edges"] if e["rel"] in ("pairs_with", "works_with")], key=lambda e: -e["weight"])[:limit]
    ids = {}
    out = ["```mermaid", "graph LR"]
    for e in keep:
        for k in (e["src"], e["dst"]):
            if k not in ids:
                ids[k] = "n%d" % len(ids)
                out.append('  %s["%s"]' % (ids[k], k.split(":", 1)[1].replace('"', "")))
        out.append("  %s -->|%s x%s| %s" % (ids[e["src"]], e["rel"].replace("_", " "), e["weight"], ids[e["dst"]]))
    return "\n".join(out + ["```"]) + "\n"


def seed_bullets(analysis, corpus):
    bullets = []
    by_pat = {}
    for r in corpus:
        for p in r["patterns"]:
            by_pat.setdefault(p, []).append(r)
    advice = {"number-led": "Open with a number or a count so the reader knows the size of the payoff.",
              "question": "Open with a question the reader already asks themselves.",
              "I-story": "Open in first person with something that happened to you.",
              "contrarian": "Open by challenging a belief your audience holds.",
              "how-to": "Open with the outcome and promise the steps.",
              "most-people": "Open with what most people get wrong or overlook.",
              "short-hook (<=8 words)": "Keep the opening line to eight words or fewer.",
              "long-hook (>=18 words)": "A hook this long is unusual in winners; split it.",
              "list (3+ numbered/bulleted lines)": "Structure the body as a numbered or bulleted list of three or more items.",
              "one-sentence lines (airy)": "Break the body into one-sentence paragraphs.",
              "has link": "Winners carry a link in the body.", "has emoji": "Winners use emoji.",
              "uses hashtags": "Winners use hashtags.", "ends with question": "End by asking a question."}
    for p in analysis["patterns"]:
        if not p["index"] or p["top_share"] < 0.05:
            continue
        sec = "hooks" if p["pattern"] in HOOKS else "structure"
        if p["index"] >= 1.15:
            ev = [r["id"] for r in sorted(by_pat.get(p["pattern"], []), key=lambda r: -r["score"])[:3]]
            bullets.append({"section": sec, "text": "%s (x%.2f: %d%% of winners vs %d%% of all posts)" % (advice.get(p["pattern"], p["pattern"]), p["index"], p["top_share"] * 100, p["all_share"] * 100), "evidence": ev, "source": "mined"})
        elif p["index"] <= 0.85 and p["all_share"] >= 0.05:
            bullets.append({"section": "avoid", "text": "Avoid %s (x%.2f: %d%% of winners vs %d%% of all posts)" % (p["pattern"], p["index"], p["top_share"] * 100, p["all_share"] * 100), "evidence": [], "source": "mined"})
    L = analysis["length"]
    bullets.append({"section": "format", "text": "Target %d to %d characters (median winner %d, all posts %d)." % (L["top_p25"], L["top_p75"], L["top_median_chars"], L["all_median_chars"]), "evidence": [], "source": "mined"})
    fm = sorted(analysis["formats"].items(), key=lambda x: -x[1]["top_share"])
    bullets.append({"section": "format", "text": "Format mix of winners: " + ", ".join("%s %d%%" % (k, v["top_share"] * 100) for k, v in fm) + ".", "evidence": [], "source": "mined"})
    days = list(analysis["timing"]["top_by_weekday"])[:3]
    if days:
        bullets.append({"section": "timing", "text": "Winners cluster on " + ", ".join(days) + " (UTC weekday); strongest posting hours UTC: " + ", ".join(str(h) for h in list(analysis["timing"]["top_by_hour_utc"])[:3]) + ".", "evidence": [], "source": "mined"})
    return bullets


def write_agents_md(niche, n_posts, n_top):
    return """# AGENTS.md: LinkedIn growth brain for %(niche)s

This file is a map. Details live one level down; open only what the task needs.
Built by growth-book from %(n_posts)d peer posts (top %(n_top)d mined).

## Brain-first rule
Before you draft, review or plan ANY LinkedIn post:
1. Read `skills/%(skill)s/SKILL.md` (under 500 lines, the working rules).
2. Run `growth-book search "<the post's topic>" --k 5` and study the winners it returns.
3. Pick bullets from `data/playbook.json`; remember their ids for the feedback step.

## Map
- `skills/%(skill)s/SKILL.md`: the ghostwriter skill (hooks, structure, length, voice, checks).
- `skills/%(skill)s/references/patterns.md`: every playbook bullet with evidence post ids.
- `skills/%(skill)s/references/topics.md`: topics the winners cover, and which hook shapes carry them.
- `skills/%(skill)s/references/voice.md`: the founder's voice fingerprint (present once `growth-book voice` has run).
- `docs/graph.md`: knowledge graph summary (pattern pairs, topic to pattern affinities).
- `docs/log.md`: what was learned and changed, newest first.
- `data/`: `playbook.json`, `graph.json`, `corpus.jsonl` (searchable winners), `voice.json`.

## Loop (run it, do not just read it)
1. Draft with the skill. Note which playbook ids you used.
2. `growth-book review draft.md --voice` and fix every flag. Each flag says how to fix it.
3. The human edits and posts. You never post.
4. 48 hours later, add the result to `results.csv` (`draft_id,bullet_ids,metric,baseline`) and run `growth-book learn results.csv`. Bullets that keep winning rise; bullets that keep losing get retired.
5. New lesson? Write a small delta (`add`, `update` or `remove` one bullet), then `growth-book curate delta.json`. Never rewrite the whole playbook.
6. `growth-book doctor` must pass before you finish.

## Hard rules
- No invented customers, numbers, quotes or results. Facts come from the founder's transcripts and files.
- Copy the shape of winning hooks, never their words.
- A human reads and edits every post before it goes out.
- Keep this file under 100 lines. Move detail into the skill references.

## Commands
`growth-book search | review | learn | curate | voice | doctor | graph`
""" % {"niche": niche, "n_posts": n_posts, "n_top": n_top, "skill": SKILL}


def write_skill_md(bullets, analysis, niche, hooks, has_voice):
    top = playbook.ranked(bullets)[:14]
    L = analysis["length"]
    body = ["---", "name: " + SKILL,
            "description: Writes and reviews LinkedIn posts for a founder in %s using hook, structure, length and topic patterns mined from %d peer posts. Use when drafting, editing or planning a LinkedIn post, or when asked to ghostwrite." % (niche, analysis["n_total"]),
            "license: MIT", "metadata:", '  generator: "growth-book %s"' % __version__, "---", "",
            "# LinkedIn ghostwriter", "",
            "Retrieval first: run `growth-book search \"<topic>\"` and read the winners before writing. Full rules and evidence: [patterns](references/patterns.md), [topics](references/topics.md)" + (", [voice](references/voice.md)." if has_voice else "."), "",
            "## Workflow",
            "1. Get the facts from the founder's transcript or files. If a fact has no source, leave it out.",
            "2. Search the winners for the topic; note which hook shapes they use.",
            "3. Write the hook first (see Hooks), then the body (see Structure).",
            "4. Run `growth-book review draft.md --voice`; fix every flag by rewriting.",
            "5. Hand to the human. Record the playbook ids you used for the feedback loop.", "",
            "## Rules (ranked by evidence; id in brackets)"]
    for sec in ("hooks", "structure", "format", "timing", "avoid"):
        bs = [b for b in top if b["section"] == sec]
        if bs:
            body.append("\n### " + sec.capitalize())
            body += ["- [%s] %s%s" % (b["id"], b["text"], " (worked %d, failed %d)" % (b["helpful"], b["harmful"]) if b["helpful"] or b["harmful"] else "") for b in bs]
    body += ["", "## Hook examples (shape only)"] + ["- " + h[:140] for h in hooks[:12]]
    body += ["", "## Checks before handing over",
             "- Hook under 25 words, standing alone without the rest.",
             "- %d to %d characters unless the founder asks for longer." % (L["top_p25"], L["top_p75"]),
             "- No AI tells (`growth-book review`), no hashtags beyond 3, no link in the first lines.",
             "- Every number and claim traces to a source the founder gave."]
    return "\n".join(body) + "\n"


def topics_md(corpus, topics, graph):
    aff = {}
    for e in graph["edges"]:
        if e["rel"] == "works_with":
            aff.setdefault(e["src"].split(":", 1)[1], []).append((e["weight"], e["dst"].split(":", 1)[1]))
    out = ["# Topics winners cover\n"]
    for t in topics:
        posts = [r for r in corpus if t in r["topics"]]
        if not posts:
            continue
        out.append("## %s (%d winners)" % (t, len(posts)))
        if t in aff:
            out.append("Hook shapes that carry it: " + ", ".join("%s (x%s)" % (p, w) for w, p in sorted(aff[t], reverse=True)[:3]))
        out += ["- %s _(score %d, %s)_" % (r["hook"][:110], r["score"], r["author"]) for r in sorted(posts, key=lambda r: -r["score"])[:4]]
        out.append("")
    return "\n".join(out)


def patterns_md(bullets):
    out = ["# Playbook\n", "Itemized rules. Counters change through `growth-book learn`. Change rules through `growth-book curate`.\n"]
    for b in playbook.ranked(bullets):
        out.append("- **%s** [%s] %s\n  evidence: %s | helpful %d | harmful %d | source %s" % (b["id"], b["section"], b["text"], ", ".join(b["evidence"]) or "none", b["helpful"], b["harmful"], b["source"]))
    return "\n".join(out) + "\n"


def build(top, rest, analysis, out, niche="your niche"):
    cand = keywords([r["text"] for r in top], top=40, min_df=2 if len(top) < 60 else 3)
    members = {t: {r["id"] for r in top if all(w in set(tokens(r["text"])) for w in t.split())} for t in cand}
    topics = []
    for t in sorted(cand, key=lambda t: (-len(t.split()), cand.index(t))):  # prefer bigrams, drop topics that cover the same posts
        if members[t] and all(len(members[t] & members[k]) / len(members[t] | members[k]) < 0.7 for k in topics):
            topics.append(t)
        if len(topics) >= 12:
            break
    corpus = build_corpus(top, rest, topics)
    graph = build_graph(corpus, analysis)
    pb_path = os.path.join(out, "data", "playbook.json")
    bullets = playbook.load(pb_path)
    if not bullets:
        for d in seed_bullets(analysis, corpus):
            d["op"] = "add"
            bullets, _ = playbook.apply_delta(bullets, [d])
    sk = os.path.join(out, "skills", SKILL)
    for d in (os.path.join(sk, "references"), os.path.join(out, "docs"), os.path.join(out, "data")):
        os.makedirs(d, exist_ok=True)
    playbook.save(pb_path, bullets)
    json.dump(graph, open(os.path.join(out, "data", "graph.json"), "w"), indent=1)
    with open(os.path.join(out, "data", "corpus.jsonl"), "w") as f:
        for r in corpus:
            f.write(json.dumps(r) + "\n")
    has_voice = os.path.exists(os.path.join(sk, "references", "voice.md"))
    open(os.path.join(sk, "SKILL.md"), "w").write(write_skill_md(bullets, analysis, niche, [r["hook"] for r in corpus], has_voice))
    open(os.path.join(sk, "references", "patterns.md"), "w").write(patterns_md(bullets))
    open(os.path.join(sk, "references", "topics.md"), "w").write(topics_md(corpus, topics, graph))
    open(os.path.join(out, "AGENTS.md"), "w").write(write_agents_md(niche, analysis["n_total"], analysis["n_top"]))
    open(os.path.join(out, "CLAUDE.md"), "w").write("@AGENTS.md\n")
    open(os.path.join(out, "docs", "graph.md"), "w").write("# Knowledge graph\n\n%d nodes, %d edges (data/graph.json).\n\nPattern pairs and topic affinities with lift of at least 1.3:\n\n%s" % (len(graph["nodes"]), len(graph["edges"]), mermaid(graph)))
    log = os.path.join(out, "docs", "log.md")
    from .playbook import now
    prev = open(log).read() if os.path.exists(log) else "# Log\n"
    open(log, "w").write(prev.split("\n", 1)[0] + "\n\n- %s: built from %d posts (top %d), %d topics, %d graph edges.\n" % (now(), analysis["n_total"], analysis["n_top"], len(topics), len(graph["edges"])) + (prev.split("\n", 1)[1].lstrip("\n") if "\n" in prev else ""))
    return {"bullets": len(bullets), "topics": topics, "nodes": len(graph["nodes"]), "edges": len(graph["edges"])}
