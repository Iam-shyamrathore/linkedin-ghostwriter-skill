---
name: linkedin-ghostwriter
description: Open-source LinkedIn ghostwriter for founders. Reads the best recent posts of 35 peers in the user's own Chrome, ranks the top 30% by engagement, mines the hooks, formats and topics that won into a linkedin-playbook skill, then drafts LinkedIn posts from founder interviews in the founder's voice and flags AI tells. Use when the user wants to grow on LinkedIn, write or ghostwrite LinkedIn posts, study competitors' or peers' top LinkedIn posts, build a personal brand, or plan founder-led content.
license: MIT
metadata:
  repo: https://github.com/Iam-shyamrathore/linkedin-ghostwriter-skill
---

# LinkedIn ghostwriter: the whole workflow

Workflow by Shubh Agrawal (x.com/ShubhAgrawal26), automated here.

Needs the `ghostwriter` CLI (Python 3.9+, no dependencies): `git clone https://github.com/Iam-shyamrathore/linkedin-ghostwriter-skill && cd linkedin-ghostwriter-skill && pip install -e .`. Work in a fresh folder for each founder (`ghostwriter init`).

1. **Peers.** Ask for the founder's niche and audience. Build `peers.txt`: 15 founders active on LinkedIn that the founder respects, plus 20 competitors, agency owners or people who talk to the same audience. Find them with web search; confirm each URL is a real `linkedin.com/in/...` profile. Show the list and get a yes.
2. **Collect.** Default route reads in the user's own logged-in Chrome through the OpenCLI Browser Bridge extension: run `ghostwriter setup` once, then `ghostwriter collect --dry-run` and `ghostwriter collect`. It reads at most 15 profiles a day, only 9:00 to 19:00 local, waits 45 to 120 s between profiles and stops at the first login page, checkpoint or rate limit. Tell the user this still uses their LinkedIn account and LinkedIn's terms prohibit automated scraping. Other routes: `--provider agent-reach`, `--provider apify`, or `ghostwriter import file.csv` for any export.
3. **Build the brain.** `ghostwriter run --niche "<niche>"` ranks (top 30%, blending global and per-author rank), mines patterns and writes `brain/`. Read `data/top.csv` yourself and add what the numbers miss as small deltas with `ghostwriter curate`. Run `ghostwriter doctor`. Point the founder's agent at `brain/AGENTS.md` and copy `brain/skills/linkedin-playbook` into its skills folder. If the founder has 10+ own posts, run `ghostwriter voice` on them, then `run` again.
4. **Questions.** `ghostwriter questions` writes `data/questions_prompt.md`. Run it and save 300 questions to `data/questions.md`.
5. **Interview.** Every two weeks the founder answers 5 to 10 questions on a 45-minute call. `ghostwriter transcribe call.m4a` (needs `CARTESIA_API_KEY` or `DEEPGRAM_API_KEY` and ffmpeg).
6. **Draft.** `ghostwriter draft data/call.txt`, then follow `data/draft_prompt.md` with the linkedin-playbook skill. Use only the founder's words and numbers. Search winners first: `ghostwriter search "<topic>"`.
7. **Review.** `ghostwriter review drafts/*.md --voice`. Fix every flag by rewriting. A human reads each post before it goes out. Never post for the founder.
8. **Feedback.** 48 hours after each post, add a row to `results.csv` (`draft_id,bullet_ids,metric,baseline`) and run `ghostwriter learn`. Retire bullets that keep failing. Re-run collect and `run` monthly, then `doctor`.

Rules: never invent customers, numbers or quotes. Never post, like, comment or message on LinkedIn for the user. Stop on any LinkedIn checkpoint and let the user clear it themselves.
