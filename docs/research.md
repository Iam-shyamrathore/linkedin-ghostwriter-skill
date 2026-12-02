# Research behind growth-book v0.2

| Source | What we took from it |
|---|---|
| [OpenAI: Harness engineering](https://openai.com/index/harness-engineering/) (Feb 2026) | AGENTS.md as a roughly 100-line table of contents; structured docs/ as system of record; linters and CI that check the knowledge base; error messages that carry the fix; recurring doc-gardening. |
| [NousResearch/hermes-agent](https://github.com/NousResearch/hermes-agent) (267K stars) | A closed learning loop: skills created and improved from experience, memory nudges, cross-session search; follows the agentskills.io standard. |
| [garrytan/gbrain](https://github.com/garrytan/gbrain) (33K stars) | One brain read by every agent; "brain-first" instructions because agents seldom call a memory nobody told them about; keyword search works with no API key. |
| [agentskills.io specification](https://agentskills.io/specification) | SKILL.md format: name rules, 1024-char description, under 500 lines, references one level deep, progressive disclosure. |
| [10xChengTu/harness-engineering](https://github.com/10xChengTu/harness-engineering) | Harness = the OS around the model; every component encodes an assumption; diagnose harness gaps before blaming the model. |
| [ACE: Agentic Context Engineering](https://arxiv.org/abs/2510.04618) (ICLR 2026) | Playbook of itemized bullets with ids and helpful/harmful counters; generate, reflect, curate; delta updates and de-duplication to avoid context collapse. |
| [LaMP](https://arxiv.org/abs/2304.11406) and [LongLaMP](https://arxiv.org/abs/2407.11016) | Personalization profiles exceed context limits; retrieve the relevant items instead of stuffing the history. |
| Existing LinkedIn skills ([EasyAIHenry/linkedin-ghostwriter](https://github.com/EasyAIHenry/linkedin-ghostwriter) and others) | Fact-check step ("no source, no fact"), lint for AI tells, human posts, log results 48 hours later. They start from the founder's own posts; growth-book starts from what wins for peers. |

| (dropped) [olgasafonova/linkedin-rs re/my_posts.md](https://github.com/olgasafonova/linkedin-rs) | profileUpdatesV2 with q=memberShareFeed, moduleKey member-shares:phone, double-encoded fsd_profile URN, start/count paging; validated live April 2026. |
| [EseToni/open-linkedin-api](https://github.com/EseToni/open-linkedin-api) (fork of the removed tomquirk/linkedin-api) | get_profile_posts: up to 100 per page, paginationToken loop, includeLongTermHistory. |
| [gacabartosz/linkedin-mcp-server](https://github.com/gacabartosz/linkedin-mcp-server), [matthewdonsemail-lab/log](https://github.com/matthewdonsemail-lab/log) | Normalized-JSON parsing of the same endpoint; counts referenced by URN in `included`. |

Not done yet: embedding-based de-duplication (Jaccard is used), a reflector that proposes deltas automatically from results (the agent writes them), and a LinkedIn-native post collector beyond the Apify actor.
