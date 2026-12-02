---
name: growth-book
description: Builds a custom LinkedIn ghostwriting skill for a founder from the best posts of 35 peers, then writes posts from interview transcripts. Use when the user wants to grow a founder's LinkedIn, mine competitors' top posts, or run the growth-book workflow.
---

# growth-book: the whole workflow, run by you

Install once: `pip install -e .` in the growth-book folder (Python 3.9+, no dependencies). Work in a fresh folder for each founder.

1. **Peers.** Ask for the founder's niche and audience. Build `peers.txt`: 15 founders active on LinkedIn that the founder respects, plus 20 competitors, agency owners or people who talk to the same audience. Find them with web search; confirm each URL is a real `linkedin.com/in/...` profile. Show the list and get a yes.
2. **Collect.** Needs a free Apify account: the free plan includes about $5 of credits each month, no card. Put the token in `.env` as `APIFY_TOKEN`. Run `growth-book collect --dry-run` first and show the cost. Then `growth-book collect` (default 60 posts per profile, $4.50 cap). Other scrapers (Bright Data's free credits, any CSV export): `growth-book import file.csv`.
3. **Rank.** `growth-book rank` keeps the top 30% by engagement, blending the global rank with each author's own rank.
4. **Build the brain.** `growth-book run --niche "<niche>"` ranks, mines and writes `brain/` (see README). Read `data/top.csv` yourself, then add anything the numbers miss as small deltas with `growth-book curate`. Run `growth-book doctor`. Give the founder's agent `brain/AGENTS.md` and copy `brain/skills/linkedin-ghostwriter` into its skills folder. If the founder has 10+ own posts, run `growth-book voice` on them, then `growth-book run` again.
5. **Questions.** `growth-book questions` writes `data/questions_prompt.md`. Run it and save the 300 questions to `data/questions.md`.
6. **Interview.** Every two weeks the founder answers 5 to 10 questions on a 45-minute call. Save the audio. `growth-book transcribe call.m4a` (needs `CARTESIA_API_KEY` or `DEEPGRAM_API_KEY` and ffmpeg).
7. **Draft.** `growth-book draft data/call.txt`, then follow `data/draft_prompt.md` using the generated skill. Use only the founder's words and numbers.
8. **Review.** `growth-book review drafts/*.md --voice`. Fix every flag by rewriting, not by swapping words. A human reads each post before it goes out. Never post for the founder.
9. **Feedback.** 48 hours after each post, write a row in `results.csv` (`draft_id,bullet_ids,metric,baseline`) and run `growth-book learn`. Propose lesson deltas with `curate`; retire bullets that keep failing. Each month re-run collect and `run` (existing bullet counters are kept), then `doctor`.

Rules: never invent customers, numbers or quotes. Respect the platform's terms and keep scraping to public posts. Stop and ask before spending more than the budget.
