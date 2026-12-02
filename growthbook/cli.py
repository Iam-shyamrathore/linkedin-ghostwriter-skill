import argparse, csv, json, os, sys
from . import __version__
from .normalize import load_any, from_apify, from_opencli, FIELDS
from .rank import rank as do_rank
from .mine import analyse, hook_of
from .lint import review
from . import providers, brain as brainmod, playbook, voice as voicemod, doctor as doctormod
from .text import BM25

DATA = "data"


def _p(*a):
    os.makedirs(DATA, exist_ok=True)
    return os.path.join(DATA, *a)


def _write_csv(path, rows, extra=()):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(FIELDS) + list(extra), extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def _load_env():
    if os.path.exists(".env"):
        for line in open(".env"):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def cmd_init(a):
    for name, body in {"peers.txt": "# One LinkedIn profile URL per line. 15 founders you respect + 20 competitors/agency owners/peers who talk to your audience.\n",
                       ".env": "APIFY_TOKEN=\n# optional, for `transcribe`:\nCARTESIA_API_KEY=\nDEEPGRAM_API_KEY=\n"}.items():
        if not os.path.exists(name):
            open(name, "w").write(body)
            print("created", name)
    print("Next: add peer URLs to peers.txt, log in to LinkedIn in Chrome with the OpenCLI Browser Bridge extension, then run `ghostwriter collect --dry-run`.")


def cmd_collect(a):
    _load_env()
    urls = [l.strip() for l in open(a.peers) if l.strip() and not l.startswith("#")]
    if not urls:
        sys.exit("peers.txt has no URLs")
    if a.provider == "chrome":
        from . import chrome
        if a.dry_run:
            done = chrome.visited_today(DATA)
            print("Chrome mode: %d profiles, %d already read today, cap %d/day, hours %s-%s, 45-120 s between profiles." % (len(urls), len(done), a.daily_cap, a.hours[0], a.hours[1]))
            return
        try:
            items = chrome.collect(urls, a.posts, DATA, a.daily_cap, tuple(a.hours))
        except chrome.BrowseStop as e:
            sys.exit(str(e))
        new = [r for r in (from_opencli(i) for i in items) if r and r["text"]]
        old = load_any(_p("posts.csv")) if os.path.exists(_p("posts.csv")) else []
        seen = {r["id"] for r in old}
        added = [r for r in new if r["id"] not in seen]
        _write_csv(_p("posts.csv"), old + added)
        print("Added %d posts; data/posts.csv now has %d." % (len(added), len(old) + len(added)))
        return
    if a.provider == "agent-reach":
        print("Browser-session mode: %d profiles, about %d to %d seconds of pacing. Use a dedicated account, not the founder's." % (len(urls), 20 * len(urls), 45 * len(urls)))
        if a.dry_run:
            return
        items = providers.agentreach_collect(urls, a.posts, (a.delay_min, a.delay_max))
        rows = [r for r in (from_opencli(i) for i in items) if r and r["text"]]
        _write_csv(_p("posts.csv"), rows)
        print("Saved %d posts to data/posts.csv" % len(rows))
        return
    est = providers.estimate_cost(len(urls), a.posts)
    print("%d profiles x %d posts = %d posts, about $%.2f at Apify's pay-per-post price." % (len(urls), a.posts, len(urls) * a.posts, est))
    if est > a.budget:
        fit = int(a.budget / providers.PRICE_PER_POST // len(urls))
        print("Over your $%.2f budget. Posts per profile that fit: %d (use --posts %d), or raise --budget." % (a.budget, fit, fit))
        if not a.force:
            sys.exit(1)
    if a.dry_run:
        return
    items, spent = providers.apify_collect(urls, a.posts, providers.token_from_env(), a.budget)
    rows = [from_apify(i) for i in items]
    with open(_p("raw.jsonl"), "w") as f:
        for i in items:
            f.write(json.dumps(i) + "\n")
    _write_csv(_p("posts.csv"), rows)
    print("Saved %d posts to data/posts.csv (estimated spend $%.2f)." % (len(rows), spent))


def cmd_import(a):
    rows = []
    for path in a.files:
        rows += load_any(path)
    _write_csv(_p("posts.csv"), rows)
    print("Imported %d posts into data/posts.csv" % len(rows))


def cmd_rank(a):
    if not os.path.exists(a.input):
        sys.exit("No posts yet at %s. Run `ghostwriter collect` (or `ghostwriter import <file>`) first." % a.input)
    rows = load_any(a.input)
    top, rest = do_rank(rows, a.keep, a.mode)
    _write_csv(_p("top.csv"), top, ("score", "rank_score"))
    _write_csv(_p("rest.csv"), rest, ("score", "rank_score"))
    print("Kept the top %d of %d posts (%.0f%%). Wrote data/top.csv" % (len(top), len(rows), a.keep * 100))


def cmd_mine(a):
    top = _csv(_p("top.csv"))
    rest = _csv(_p("rest.csv"))
    an = analyse(top, rest)
    json.dump(an, open(_p("analysis.json"), "w"), indent=2)
    print("Wrote data/analysis.json\nTop patterns:")
    for p in [q for q in an["patterns"] if q["index"]][:5]:
        print("  x%s  %s (%d%% of winners)" % (p["index"], p["pattern"], p["top_share"] * 100))


def cmd_brain(a):
    top = _csv(_p("top.csv"))
    rest = _csv(_p("rest.csv"))
    an = json.load(open(_p("analysis.json"))) if os.path.exists(_p("analysis.json")) else analyse(top, rest)
    info = brainmod.build(top, rest, an, a.out, a.niche)
    print("Brain written to %s/: %d playbook bullets, %d topics, graph %d nodes / %d edges." % (a.out, info["bullets"], len(info["topics"]), info["nodes"], info["edges"]))
    print("Topics:", ", ".join(info["topics"]))
    print("Next: `ghostwriter doctor`, then point your agent at %s/AGENTS.md" % a.out)


def cmd_run(a):
    cmd_rank(argparse.Namespace(input=_p("posts.csv"), keep=a.keep, mode="blend"))
    cmd_mine(a)
    cmd_brain(a)


def cmd_search(a):
    path = os.path.join(a.brain, "data", "corpus.jsonl")
    corpus = [json.loads(l) for l in open(path)]
    idx = BM25([r["text"] for r in corpus])
    hits = idx.search(a.query, a.k * 3)
    shown = 0
    for i, sc in hits:
        r = corpus[i]
        if a.pattern and a.pattern not in r["patterns"]:
            continue
        print("[%.1f] %s | score %d | %s | %s" % (sc, r["id"], r["score"], r["author"], ", ".join(r["patterns"][:3])))
        print("   HOOK: " + r["hook"][:160])
        if a.full:
            print("   " + r["text"][:900].replace("\n", "\n   "))
        shown += 1
        if shown >= a.k:
            break
    if not shown:
        print("No match. Try broader words, or list topics in %s/skills/*/references/topics.md" % a.brain)


def cmd_voice(a):
    posts = []
    for f in a.files:
        posts += voicemod.split_posts(f)
    fp = voicemod.fingerprint(posts)
    os.makedirs(os.path.join(a.brain, "data"), exist_ok=True)
    json.dump(fp, open(os.path.join(a.brain, "data", "voice.json"), "w"), indent=2)
    ref = os.path.join(a.brain, "skills", brainmod.SKILL, "references")
    os.makedirs(ref, exist_ok=True)
    open(os.path.join(ref, "voice.md"), "w").write(voicemod.render(fp))
    print("Voice fingerprint from %d posts written. Re-run `ghostwriter brain` to link it in SKILL.md." % len(posts))


def cmd_learn(a):
    pb = os.path.join(a.brain, "data", "playbook.json")
    with open(a.results, newline="") as f:
        rows = list(csv.DictReader(f))
    bullets, log = playbook.learn(playbook.load(pb), rows)
    playbook.save(pb, bullets)
    print("\n".join(log))
    for b in playbook.retire_candidates(bullets):
        print("RETIRE candidate:", b["id"], b["text"][:70])


def cmd_curate(a):
    pb = os.path.join(a.brain, "data", "playbook.json")
    delta = json.load(open(a.delta))
    bullets, log = playbook.apply_delta(playbook.load(pb), delta if isinstance(delta, list) else [delta])
    playbook.save(pb, bullets)
    print("\n".join(log))


def cmd_setup(a):
    from . import chrome
    try:
        ok = chrome.setup()
    except RuntimeError as e:
        sys.exit(str(e))
    sys.exit(0 if ok else 1)


def cmd_doctor(a):
    issues = doctormod.check(a.brain)
    for lvl, msg, fix in issues:
        print("%s: %s\n   Fix: %s" % (lvl, msg, fix))
    errs = [i for i in issues if i[0] == "ERROR"]
    print("brain is healthy" if not issues else "%d error(s), %d warning(s)" % (len(errs), len(issues) - len(errs)))
    sys.exit(1 if errs else 0)


def _csv(path):
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        for k in ("likes", "comments", "shares", "n_images"):
            r[k] = int(r.get(k) or 0)
    return rows


def cmd_questions(a):
    top = _csv(_p("top.csv"))
    hooks = "\n".join("- " + hook_of(r["text"])[:140] for r in top[:40])
    prompt = ("# Task: 300 interview questions\n\nYou are the ghostwriter for a founder. Below are the first lines of the best-performing "
              "posts among their peers. Group them into 10 to 12 topics, then write 300 questions (25 to 30 per topic) the founder can answer "
              "out loud in 2 minutes each, in their own words. Questions must pull out stories, numbers, mistakes and opinions that only the "
              "founder has, so each answer can become a post in the proven formats. Output a numbered list grouped by topic.\n\n"
              "## Winning first lines\n%s\n" % hooks)
    open(_p("questions_prompt.md"), "w").write(prompt)
    print("Wrote data/questions_prompt.md. Give it to your agent (Claude Code, Codex...) to produce data/questions.md.")


def cmd_transcribe(a):
    _load_env()
    from .transcribe import transcribe
    text = transcribe(a.audio)
    out = a.out or _p(os.path.splitext(os.path.basename(a.audio))[0] + ".txt")
    open(out, "w").write(text)
    print("Wrote", out)


def cmd_draft(a):
    text = open(a.transcript).read()
    prompt = ("# Task: turn an interview transcript into LinkedIn drafts\n\nUse the skill at brain/skills/linkedin-playbook/SKILL.md. From the transcript below write "
              "%d posts, each from one answer, using the winning hook shapes and the length range in the skill. Keep the founder's wording "
              "and numbers; invent nothing. Output one draft per file block, then run `ghostwriter review` on each.\n\n## Transcript\n%s\n" % (a.n, text))
    open(_p("draft_prompt.md"), "w").write(prompt)
    print("Wrote data/draft_prompt.md for your agent.")


def cmd_review(a):
    bad = 0
    vp = os.path.join(a.brain, "data", "voice.json")
    voice = json.load(open(vp)) if a.voice and os.path.exists(vp) else None
    for path in a.files:
        text = open(path).read()
        issues = review(text)
        if voice:
            for d in voicemod.drift(voicemod.fingerprint([text]), voice):
                issues.append({"line": 0, "found": "%s %s" % (d["metric"], d["draft"]), "why": "drifts from your voice. " + d["fix"]})
        print("%s: %s" % (path, "clean" if not issues else "%d issue(s)" % len(issues)))
        for i in issues:
            print("  line %s: '%s' - %s" % (i["line"], i["found"], i["why"]))
        bad += len(issues)
    sys.exit(1 if bad else 0)


def main():
    ap = argparse.ArgumentParser(prog="ghostwriter", description="Turn peers' best LinkedIn posts into a ghostwriting skill.")
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init").set_defaults(f=cmd_init)
    c = sub.add_parser("collect", help="read peers' posts: your own Chrome by default (no API), or agent-reach / Apify")
    c.add_argument("--peers", default="peers.txt")
    c.add_argument("--posts", type=int, default=60, help="posts per profile")
    c.add_argument("--budget", type=float, default=4.50, help="USD cap; the free Apify plan gives about $5 a month")
    c.add_argument("--provider", choices=["chrome", "agent-reach", "apify"], default="chrome", help="chrome = browse in your own Chrome (no API, no credits); agent-reach = the same in the agent-reach headless browser; apify = paid API")
    c.add_argument("--daily-cap", type=int, default=15, help="max profiles read per day (chrome)")
    c.add_argument("--hours", type=int, nargs=2, default=[9, 19], help="local browsing window, e.g. 9 19 (chrome)")
    c.add_argument("--delay-min", type=float, default=20, help="seconds between profiles (agent-reach)")
    c.add_argument("--delay-max", type=float, default=45)
    c.add_argument("--dry-run", action="store_true")
    c.add_argument("--force", action="store_true")
    c.set_defaults(f=cmd_collect)
    i = sub.add_parser("import", help="load posts exported from any other scraper (CSV or JSON)")
    i.add_argument("files", nargs="+")
    i.set_defaults(f=cmd_import)
    r = sub.add_parser("rank")
    r.add_argument("--input", default=_p("posts.csv"))
    r.add_argument("--keep", type=float, default=0.30)
    r.add_argument("--mode", choices=["blend", "global", "author"], default="blend")
    r.set_defaults(f=cmd_rank)
    sub.add_parser("mine", help="analyse hooks, formats, length, timing").set_defaults(f=cmd_mine)
    for nm, fn in (("brain", cmd_brain), ("run", cmd_run)):
        b = sub.add_parser(nm, help="build the agent brain (docs tree, playbook, graph, skill)" if nm == "brain" else "rank + mine + brain in one go")
        b.add_argument("--out", default="brain")
        b.add_argument("--niche", default="your niche")
        b.add_argument("--keep", type=float, default=0.30)
        b.set_defaults(f=fn)
    q = sub.add_parser("search", help="BM25 search over the winning posts")
    q.add_argument("query")
    q.add_argument("--k", type=int, default=5)
    q.add_argument("--pattern")
    q.add_argument("--full", action="store_true")
    q.add_argument("--brain", default="brain")
    q.set_defaults(f=cmd_search)
    vo = sub.add_parser("voice", help="fingerprint the founder's own posts")
    vo.add_argument("files", nargs="+")
    vo.add_argument("--brain", default="brain")
    vo.set_defaults(f=cmd_voice)
    le = sub.add_parser("learn", help="credit or blame playbook bullets from post results")
    le.add_argument("results")
    le.add_argument("--brain", default="brain")
    le.set_defaults(f=cmd_learn)
    cu = sub.add_parser("curate", help="apply a small add/update/remove delta to the playbook")
    cu.add_argument("delta")
    cu.add_argument("--brain", default="brain")
    cu.set_defaults(f=cmd_curate)
    sub.add_parser("setup", help="patch the installed OpenCLI so it can read LinkedIn's current activity page").set_defaults(f=cmd_setup)
    dc = sub.add_parser("doctor", help="check the brain mechanically")
    dc.add_argument("--brain", default="brain")
    dc.set_defaults(f=cmd_doctor)
    sub.add_parser("questions").set_defaults(f=cmd_questions)
    t = sub.add_parser("transcribe")
    t.add_argument("audio")
    t.add_argument("--out")
    t.set_defaults(f=cmd_transcribe)
    d = sub.add_parser("draft")
    d.add_argument("transcript")
    d.add_argument("-n", type=int, default=6)
    d.set_defaults(f=cmd_draft)
    v = sub.add_parser("review")
    v.add_argument("files", nargs="+")
    v.add_argument("--voice", action="store_true", help="also check drift from the founder's voice fingerprint")
    v.add_argument("--brain", default="brain")
    v.set_defaults(f=cmd_review)
    a = ap.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
