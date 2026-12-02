# LinkedIn Ghostwriter Skill for Claude Code and Codex

An open-source **LinkedIn ghostwriter** that learns from the people already winning in your space. Give it 35 LinkedIn profiles. It reads their recent posts in your own logged-in Chrome (no scraping API, no credits), keeps the top 30% by engagement, finds the hooks, formats, topics and post length that won, and turns them into an agent skill your Claude Code, Codex or Hermes agent reads before it writes a LinkedIn post. Then it turns founder interview recordings into drafts in the founder's voice and flags anything that sounds like AI.

Use it for LinkedIn growth, personal branding, founder-led content and LinkedIn post writing for B2B, without a ghostwriting agency. MIT, $0, nothing posts automatically.

```bash
npx skills add Iam-shyamrathore/linkedin-ghostwriter-skill   # the agent skill
git clone https://github.com/Iam-shyamrathore/linkedin-ghostwriter-skill && cd linkedin-ghostwriter-skill && pip install -e .   # the `ghostwriter` CLI it runs
```

**Credit:** the workflow is [Shubh Agrawal](https://x.com/ShubhAgrawal26)'s. As an intern who found LinkedIn cringe, he grew his founder's profile from 2,000 to 33,000 followers and booked 4,000+ sales calls without a ghostwriting agency, then shared how in a short video: pick 35 peers, pull their last 200 posts each, keep the top 30%, turn them into a Claude skill he called LinkedIn Ghostwriter, interview the founder every two weeks, turn answers into posts, edit by hand, post. This repo automates his steps.

**Live run, 2 Dec 2026:** 42 posts read from Lara Acosta, Alex Hormozi and Justin Welsh in one guarded run. Top 13 kept. More than half of the winners opened by challenging a belief (53% of winners vs 35% of all posts); number-led openers were 2.15x more common among winners.

## What you get: an agent brain, not a prompt

`ghostwriter run` turns the scraped posts into a folder your agent navigates (default `brain/`):

```
brain/
  AGENTS.md                      map under 100 lines + the brain-first rule + the learning loop
  CLAUDE.md                      "@AGENTS.md" so Claude Code reads the same file
  skills/linkedin-playbook/
    SKILL.md                     agentskills.io-valid, under 500 lines, ranked rules with ids
    references/patterns.md       every playbook bullet with evidence post ids
    references/topics.md         topics winners cover and which hook shapes carry them
    references/voice.md          the founder's voice fingerprint
  docs/graph.md, docs/log.md     graph summary (Mermaid) and a changelog
  data/playbook.json             ACE-style bullets with helpful/harmful counters
  data/graph.json                knowledge graph: authors, posts, patterns, topics, formats
  data/corpus.jsonl              the winners, tagged, searchable with BM25
```

Why it is built this way (sources in `docs/research.md`):
- **Map, not manual.** OpenAI's harness-engineering write-up found one giant AGENTS.md crowds out the task and goes stale, so the entry file is a table of contents (about 100 lines) over a structured docs tree. `ghostwriter doctor` enforces it mechanically, with a "Fix:" line on every error.
- **Brain-first rule.** gbrain's lesson: agents rarely use a memory nobody told them about, so AGENTS.md makes searching the brain step one of every draft.
- **Closed learning loop.** Like Hermes Agent, the brain learns from results: `learn` credits or blames the playbook bullets a draft used, `curate` applies small add/update/remove deltas, and failing bullets become retire candidates.
- **Deltas, not rewrites.** Agentic Context Engineering (ACE, ICLR 2026) shows that rewriting a whole context makes it collapse into a weaker summary, while itemized bullets updated by small deltas keep their detail. Near-duplicate bullets merge instead of piling up.
- **Retrieve, don't stuff.** LaMP and LongLaMP find that a person's history is too long to put in the prompt and that retrieving the relevant items works better, so winners are BM25-searchable (`ghostwriter search "pricing" --pattern number-led`).
- **Standard skill format.** The skill follows the agentskills.io spec (name rules, 1024-char description, under 500 lines, references one level deep), so it loads in Claude Code, Codex, Hermes and others.

## Pipeline

```
peers.txt -> collect -> rank -> mine -> brain/ -> search -> draft -> review --voice -> human posts
                                          ^                                              |
                                          +---- curate <- learn <- results.csv <---------+
```

| Step | Command | Needs |
|---|---|---|
| Collect posts | `ghostwriter collect` | Chrome + OpenCLI Browser Bridge (no key); `APIFY_TOKEN` only with `--provider apify` |
| Use any other scraper | `ghostwriter import export.csv` | a CSV or JSON export |
| Rank, mine, build the brain | `ghostwriter run --niche "B2B outbound"` | nothing |
| Search the winners | `ghostwriter search "topic" --k 5` | nothing |
| Founder voice fingerprint | `ghostwriter voice founder_posts.md` | the founder's own posts |
| 300 interview questions | `ghostwriter questions` | your agent runs the prompt |
| Speech to text | `ghostwriter transcribe call.m4a` | `CARTESIA_API_KEY` or `DEEPGRAM_API_KEY`, ffmpeg |
| Drafts from a transcript | `ghostwriter draft data/call.txt` | your agent runs the prompt |
| Lint for AI tells and voice drift | `ghostwriter review draft.md --voice` | nothing |
| Learn from results | `ghostwriter learn results.csv` | `draft_id,bullet_ids,metric,baseline` |
| Change the playbook | `ghostwriter curate delta.json` | a list of `{op, ...}` deltas |
| Health check | `ghostwriter doctor` | nothing |

No LLM key is needed inside the tool. Your own agent (Claude Code, Codex, Hermes) is the writer.

## Ways to collect posts (your Chrome by default, no API)

- **Apify** (built in). Sign up at apify.com, no card. The free plan includes about $5 of monthly platform credits (check apify.com/pricing). Copy the token from Settings > Integrations into `.env`. The collector uses the `harvestapi/linkedin-profile-posts` actor, no LinkedIn cookies needed, priced at $0.002 per post on the free tier: 35 profiles x 60 posts = 2,100 posts, about $4.20. `collect` shows the cost first and stops at your budget (default $4.50).
- **Your own Chrome (default, no API, no credits).** `ghostwriter collect` opens each peer's activity page in your everyday Chrome through the OpenCLI Browser Bridge extension, reads what is rendered and clicks Load more, like a person scrolling. It uses your home IP and your existing LinkedIn login, and calls no API (the login check reads the cookie and the page address only). Guardrails, modelled on how outbound tools protect accounts: browsing only between `--hours` (default 9 to 19 local), at most `--daily-cap` profiles a day (default 15, counted across runs in `data/browse_log.json`, so 35 peers take three days), 45 to 120 seconds between profiles, and a full stop at the first login page, security checkpoint or rate limit. Re-running continues where it left off and appends to `data/posts.csv`. Run `ghostwriter setup` once: it applies `integrations/opencli-linkedin-posts-selector.patch` to OpenCLI 1.8.7 (finds post cards on the 2026 layout, scrolls the feed container, skips sidebar buttons). The guardrails lower the risk but do not remove it: LinkedIn's User Agreement prohibits automated scraping, and this reads with your own account. If it stops with `ATTACH_FAILED ... chrome-extension:// URL of different extension`, Chrome is refusing the debugger because another extension injects a frame into every page (Apollo.io, Loom, Honey and screen recorders do this). Set that extension's site access to "On click" in `chrome://extensions` and run again.
- **The same in agent-reach's headless browser.** `ghostwriter collect --provider agent-reach` reads each profile's activity page through [agent-reach](https://github.com/Panniantong/Agent-Reach) and OpenCLI, using a LinkedIn session that agent-reach copies (read-only) from a connected local browser into its own Reach browser. Setup: `agent-reach add linkedin`, log in yourself in the window it opens, apply `integrations/agent-reach-linkedin-posts.patch` (adds `agent-reach linkedin posts <url>`) and `integrations/opencli-linkedin-posts-selector.patch` (OpenCLI 1.8.7 no longer finds posts on LinkedIn's current layout), then `collect --provider agent-reach`. Live test on 1 Dec 2026 against one public profile: 30 of 30 requested posts came back (29 kept after dropping a repost of someone else's post), each with text, reactions, comments and reposts parsed from the rendered card, and quote posts split from the post they quote. The OpenCLI patch fixes three things on LinkedIn's 2026 layout: post cards are found again, the card expander no longer clicks a link that navigated away from the activity page, and collection clicks Load more (about 5 posts per click) instead of scrolling. Other limits: dates are relative ("2d"), reposts of other people's posts are dropped, impressions only appear on your own posts and runs slowly with a 20 to 45 second pause between profiles. LinkedIn's User Agreement prohibits automated scraping and restricts accounts that do it: use a dedicated account you can afford to lose, never the founder's. It stops at the first login, rate-limit or block signal.
- **Bright Data**: new accounts get 5,000 free credits a month with no card (about $7.50), usable on its LinkedIn scrapers. Export the result and use `ghostwriter import`.
- **Any other scraper**: export CSV or JSON with columns like `text`, `author`, `likes`, `comments`, `shares`, `date`. `import` maps common names.

Check each provider's current prices and terms before you run a large job. Scrape public posts only.

## Quick start

```bash
git clone https://github.com/Iam-shyamrathore/linkedin-ghostwriter-skill && cd linkedin-ghostwriter-skill
pip install -e .
ghostwriter init            # creates peers.txt and .env
# add 35 LinkedIn profile URLs to peers.txt
# Chrome: install the OpenCLI Browser Bridge extension, stay logged in to LinkedIn
ghostwriter setup           # patches OpenCLI once
ghostwriter collect --dry-run
ghostwriter collect         # 15 profiles a day, 9:00 to 19:00, re-run to continue
ghostwriter run --niche "your niche"
ghostwriter doctor
ghostwriter questions
```

## How ranking works

Score = likes + 2 x comments + 3 x shares. Ranking blends each post's global percentile with its percentile among that author's own posts, so a 500-follower founder's breakout post counts as much as a big account's average one.

## Status

Tested end to end on synthetic Apify-shaped data (`python -m unittest discover -s tests`): import, rank, mine (a planted pattern surfaces at x2.5), brain build, doctor (passes, and catches an oversized AGENTS.md), search, voice drift, learn, curate (near-duplicates merge), budget guard and lint. The live Apify call follows the actor's published input and output schema but has not been run against a real token yet, and the Deepgram path is untested. The Cartesia transcription request is the one used to transcribe the source video.

MIT licensed.
