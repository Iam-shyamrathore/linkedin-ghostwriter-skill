import json, os, random, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def synthetic(n_authors=6, per=50, seed=1):
    """Synthetic posts in the Apify harvestapi shape. Number-led hooks get a planted boost so mining can find it."""
    random.seed(seed)
    items = []
    for a in range(n_authors):
        base = random.choice([80, 300, 1500])
        for i in range(per):
            numbered = random.random() < 0.3
            hook = ("%d things I learned running outbound at %s" % (random.randint(3, 9), "Acme%d" % a)) if numbered else "Thoughts on week %d of the job" % i
            body = hook + "\n\n" + "\n\n".join("Line %d of the post." % j for j in range(random.randint(2, 8)))
            boost = 3 if numbered else 1
            items.append({"type": "post", "id": "%d-%d" % (a, i), "linkedinUrl": "https://example.invalid/%d-%d" % (a, i),
                          "content": body, "author": {"name": "Author %d" % a, "publicIdentifier": "a%d" % a, "info": "Founder"},
                          "postedAt": {"date": "2026-11-%02dT09:00:00.000Z" % (1 + i % 28)},
                          "postImages": [{}] if random.random() < 0.2 else [],
                          "engagement": {"likes": int(base * boost * random.uniform(.3, 1.5)), "comments": int(base * boost * random.uniform(.01, .1)), "shares": random.randint(0, 5)}})
    return items


class Pipeline(unittest.TestCase):
    def run_cli(self, wd, *args):
        return subprocess.run([sys.executable, "-m", "growthbook", *args], cwd=wd, capture_output=True, text=True,
                              env=dict(os.environ, PYTHONPATH=ROOT))

    def test_end_to_end(self):
        with tempfile.TemporaryDirectory() as wd:
            with open(os.path.join(wd, "export.json"), "w") as f:
                json.dump(synthetic(), f)
            for args in (("import", "export.json"), ("rank", "--keep", "0.3")):
                r = self.run_cli(wd, *args); self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("top 90 of 300", r.stdout)
            r = self.run_cli(wd, "mine"); self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("number-led", r.stdout)  # the planted pattern must surface
            r = self.run_cli(wd, "brain", "--niche", "B2B outbound"); self.assertEqual(r.returncode, 0, r.stderr)
            for f in ("AGENTS.md", "CLAUDE.md", "skills/linkedin-ghostwriter/SKILL.md", "skills/linkedin-ghostwriter/references/patterns.md",
                      "data/playbook.json", "data/graph.json", "data/corpus.jsonl", "docs/graph.md"):
                self.assertTrue(os.path.exists(os.path.join(wd, "brain", f)), f)
            with open(os.path.join(wd, "brain", "AGENTS.md")) as f:
                self.assertLessEqual(len(f.read().splitlines()), 100)
            r = self.run_cli(wd, "doctor"); self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            r = self.run_cli(wd, "search", "outbound things learned", "--k", "3"); self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("HOOK:", r.stdout)
            # voice
            with open(os.path.join(wd, "mine.md"), "w") as f:
                f.write("I don't love long posts. We ship small.\n\nI tried it and it worked.\n---\nI think shorter is better. We can't waste your time.\n")
            r = self.run_cli(wd, "voice", "mine.md"); self.assertEqual(r.returncode, 0, r.stderr)
            with open(os.path.join(wd, "d.md"), "w") as f:
                f.write("Organizations should endeavor to systematically operationalize cross-functional alignment across the entire enterprise value chain going forward.")
            r = self.run_cli(wd, "review", "d.md", "--voice")
            self.assertEqual(r.returncode, 1)
            self.assertIn("drifts from your voice", r.stdout)
            # feedback loop: learn then curate
            pb = json.load(open(os.path.join(wd, "brain", "data", "playbook.json")))["bullets"]
            bid = pb[0]["id"]
            with open(os.path.join(wd, "results.csv"), "w") as f:
                f.write("draft_id,bullet_ids,metric,baseline\nd1,%s,500,100\nd2,%s,10,100\n" % (bid, bid))
            r = self.run_cli(wd, "learn", "results.csv"); self.assertEqual(r.returncode, 0, r.stderr)
            pb2 = json.load(open(os.path.join(wd, "brain", "data", "playbook.json")))["bullets"]
            self.assertEqual((pb2[0]["helpful"], pb2[0]["harmful"]), (1, 1))
            with open(os.path.join(wd, "delta.json"), "w") as f:
                json.dump([{"op": "add", "section": "hooks", "text": pb[0]["text"] + " today"}, {"op": "add", "section": "avoid", "text": "Never open with a greeting such as hope you are well"}], f)
            r = self.run_cli(wd, "curate", "delta.json"); self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("merged into", r.stdout)   # near-duplicate merged, not appended
            self.assertIn("added pb-", r.stdout)
            r = self.run_cli(wd, "doctor"); self.assertEqual(r.returncode, 0, r.stdout)

    def test_doctor_catches_bad_brain(self):
        with tempfile.TemporaryDirectory() as wd:
            json.dump(synthetic(), open(os.path.join(wd, "e.json"), "w"))
            for args in (("import", "e.json"), ("run",)):
                self.run_cli(wd, *args)
            with open(os.path.join(wd, "brain", "AGENTS.md"), "a") as f:
                f.write("\nfiller\n" * 120)
            r = self.run_cli(wd, "doctor")
            self.assertEqual(r.returncode, 1)
            self.assertIn("Fix:", r.stdout)

    def test_collect_budget_guard(self):
        with tempfile.TemporaryDirectory() as wd:
            open(os.path.join(wd, "peers.txt"), "w").write("\n".join("https://www.linkedin.com/in/p%d/" % i for i in range(35)))
            r = self.run_cli(wd, "collect", "--provider", "apify", "--posts", "200", "--dry-run")
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("Over your $4.50 budget", r.stdout)
            r = self.run_cli(wd, "collect", "--provider", "apify", "--posts", "60", "--dry-run")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_agentreach_provider_offline(self):
        sys.path.insert(0, ROOT)
        from growthbook import providers
        from growthbook.normalize import from_opencli
        row = {"body": "5 lessons from outbound", "author": "A B", "reactions": "1.2K", "comments": "34", "reposts": 7,
               "posted_at": "2w", "media": "image", "media_urls": ["x"], "url": "https://www.linkedin.com/posts/ab_x-activity-7329207003942125568-AbCd"}
        ok = lambda u: type("R", (), {"stdout": json.dumps({"ok": True, "items": [{"raw": row}]}), "stderr": ""})()
        got = providers.agentreach_collect(["u1", "u2"], 5, delay=None, log=lambda *a: None, run=ok)
        self.assertEqual(len(got), 2)
        n = from_opencli(got[0])
        self.assertEqual((n["likes"], n["comments"], n["shares"], n["kind"], n["id"]), (1200, 34, 7, "image", "7329207003942125568"))
        raw = ("Feed post Bill Gates \u2022 3rd+ Chair View my newsletter 6d \u2022 Follow Nick is masterful at this. \u2026 more "
               "Gates Foundation 1w \u2022 Follow Children deserve the chance to grow up healthy. \u2026 more 488 67 33 \u200b")
        q = from_opencli({"raw_text": raw, "author": "Bill Gates", "url": "https://www.linkedin.com/feed/update/urn:li:share:7530691643193311232/"})
        self.assertEqual((q["text"], q["kind"], q["likes"], q["comments"], q["shares"], q["date"]), ("Nick is masterful at this.", "quote", 488, 67, 33, "6d"))
        person = ("Feed post Bill Gates • 3rd+ View my newsletter 2w • Follow This is thought-provoking. Vivek Varma • 3rd+ "
                  "ceo, Emes Project 1mo • Follow The more I have thought about AI. 859 129 49 ​")
        self.assertEqual(from_opencli({"raw_text": person})["text"], "This is thought-provoking.")
        org = ("Feed post A • 3rd+ 1mo • Follow Good grid planning matters.​ Breakthrough Energy 1mo • Follow Announcing OpenGrid. 5 1 1")
        self.assertEqual(from_opencli({"raw_text": org})["text"], "Good grid planning matters.​")
        coauth = ("Feed post Bill Gates • 3rd+ View my newsletter with Breakthrough Energy • 1mo • Follow Some fuel could start with algae. 2,438 261 20")
        self.assertEqual(from_opencli({"raw_text": coauth, "body": "View my newsletter with Breakthrough Energy • 1mo •"})["text"], "Some fuel could start with algae.")
        self.assertEqual(from_opencli({"raw_text": "Feed post A 1d • Follow Hi there. 1 2 3", "author": "Justin Welsh • 2nd"})["author"], "Justin Welsh")
        from growthbook.text import tokens
        self.assertEqual(tokens("That's Hormozi's offer: https://x.com/a lnkd.in/b sales"), ["hormozi", "offer", "sales"])
        self.assertIsNone(from_opencli({"raw_text": "Feed post Bill Gates reposted this Gates Foundation 1w \u2022 Follow Measles vaccines work. 310 34 34"}))
        blocked = lambda u: type("R", (), {"stdout": json.dumps({"ok": False, "error": {"code": "NEED_LOGIN", "message": "no session"}}), "stderr": ""})()
        with self.assertRaises(providers.ProviderError):
            providers.agentreach_collect(["u1"], 5, delay=None, log=lambda *a: None, run=blocked)

    def test_chrome_guardrails_offline(self):
        sys.path.insert(0, ROOT)
        import datetime
        from growthbook import chrome
        row = {"raw_text": "Feed post A \u2022 1st 2d \u2022 Follow Five lessons from outbound. 10 2 1 \u200b", "url": "https://www.linkedin.com/feed/update/urn:li:activity:7532667944489689088/"}
        urls = ["https://www.linkedin.com/in/p%d/" % i for i in range(5)]
        at = lambda h: (lambda: datetime.datetime(2026, 12, 2, h, 0))
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(chrome.BrowseStop):  # outside working hours
                chrome.collect(urls, 5, d, now=at(23), reader=lambda *a: [row], profile="x", log=lambda *a: None)
            got = chrome.collect(urls, 5, d, daily_cap=3, now=at(10), reader=lambda *a: [row], profile="x", sleep=lambda s: None, log=lambda *a: None)
            self.assertEqual(len(got), 3)  # cap respected
            self.assertEqual(len(chrome.visited_today(d)), 3)
            with self.assertRaises(chrome.BrowseStop):  # cap already used today
                chrome.collect(urls, 5, d, daily_cap=3, now=at(11), reader=lambda *a: [row], profile="x", log=lambda *a: None)
        with tempfile.TemporaryDirectory() as d:
            def blocked(u, l, p):
                raise chrome.BrowseStop("CAPTCHA_REQUIRED: checkpoint")
            msgs = []
            got = chrome.collect(urls, 5, d, now=at(10), reader=blocked, profile="x", sleep=lambda s: None, log=msgs.append)
            self.assertEqual(got, [])
            self.assertTrue(any("STOP" in m for m in msgs))
            self.assertEqual(chrome.visited_today(d), [])  # a stop does not burn the day's cap
        # Real OpenCLI output: folded YAML message, extension attach conflict -> stop with the fix.
        folded = ("ok: false\nerror:\n  code: COMMAND_EXEC\n  message: >-\n    Pre-navigation to https://www.linkedin.com failed: attach failed: Cannot access a chrome-extension:// URL of\n"
                  "    different extension. Tip: another Chrome extension may be interfering\n  help: Check the extension.\n")
        self.assertEqual(chrome._field(folded, "code"), "COMMAND_EXEC")
        self.assertIn("URL of different extension", chrome._field(folded, "message"))
        with self.assertRaises(chrome.BrowseStop) as cm:
            chrome._raise_for(folded, "")
        self.assertIn("On click", str(cm.exception))
        with self.assertRaises(RuntimeError):
            chrome._raise_for("error:\n  code: SELECTOR_MISS\n  message: no cards\n", "")
        self.assertEqual(chrome._raise_for("error:\n  code: EMPTY_RESULT\n  message: none\n", ""), [])

    def test_lint(self):
        with tempfile.TemporaryDirectory() as wd:
            open(os.path.join(wd, "d.md"), "w").write("It's not a tool, it's a movement — let's dive in.\n\nWe leverage the landscape.")
            r = self.run_cli(wd, "review", "d.md")
            self.assertEqual(r.returncode, 1)
            self.assertIn("em/en dash", r.stdout)


if __name__ == "__main__":
    unittest.main()
