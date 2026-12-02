"""Scraper providers. Apify is built in; any other scraper can be used through `growth-book import`."""
import json, os, time, urllib.request, urllib.error

APIFY = "https://api.apify.com/v2"
ACTOR = "harvestapi~linkedin-profile-posts"
PRICE_PER_POST = 0.002  # Apify FREE tier price of this actor (pay per post). Check the actor page for changes.


class ProviderError(RuntimeError):
    pass


def _req(method, url, token=None, body=None, timeout=60):
    data = json.dumps(body).encode() if body is not None else None
    h = {"Content-Type": "application/json"}
    if token:
        h["Authorization"] = "Bearer " + token
    req = urllib.request.Request(url, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode() or "null")
    except urllib.error.HTTPError as e:
        raise ProviderError("HTTP %s from %s: %s" % (e.code, url.split("?")[0], e.read().decode()[:300]))


def estimate_cost(n_profiles, posts_per_profile):
    return n_profiles * posts_per_profile * PRICE_PER_POST


def apify_collect(urls, posts_per_profile, token, max_cost_usd, batch=10, log=print, months=None):
    """Run the actor in batches of `batch` profiles. Stops before the budget is exceeded."""
    items, spent = [], 0.0
    for i in range(0, len(urls), batch):
        chunk = urls[i:i + batch]
        cost = estimate_cost(len(chunk), posts_per_profile)
        if spent + cost > max_cost_usd + 1e-9:
            log("Budget reached ($%.2f of $%.2f). Skipping %d remaining profiles." % (spent, max_cost_usd, len(urls) - i))
            break
        body = {"targetUrls": chunk, "maxPosts": posts_per_profile,
                "includeReposts": False, "includeQuotePosts": True}
        if months:
            body["postedLimit"] = {3: "3months", 6: "6months", 12: "year"}.get(months, "year")
        run = _req("POST", "%s/acts/%s/runs?maxTotalChargeUsd=%.4f" % (APIFY, ACTOR, cost * 1.25),
                   token, body)["data"]
        log("Apify run %s started for %d profiles" % (run["id"], len(chunk)))
        while run["status"] in ("READY", "RUNNING"):
            time.sleep(5)
            run = _req("GET", "%s/actor-runs/%s" % (APIFY, run["id"]), token)["data"]
        if run["status"] != "SUCCEEDED":
            raise ProviderError("Apify run %s ended as %s" % (run["id"], run["status"]))
        got = _req("GET", "%s/datasets/%s/items?format=json&clean=true" % (APIFY, run["defaultDatasetId"]),
                   token, timeout=120)
        items.extend(got)
        spent += len(got) * PRICE_PER_POST
        log("  got %d posts (running estimate $%.2f)" % (len(got), spent))
    return items, spent


def token_from_env():
    t = os.environ.get("APIFY_TOKEN")
    if not t:
        raise ProviderError("Set APIFY_TOKEN (free account at apify.com, Settings > Integrations). See README.")
    return t


def agentreach_collect(urls, posts_per_profile, delay=(20, 45), log=print, run=None):
    """No-API path: `agent-reach linkedin posts <url>` drives a logged-in browser session (OpenCLI).
    Needs agent-reach with the LinkedIn `posts` action (integrations/agent-reach-linkedin-posts.patch).
    Stops at the first login, rate-limit or block signal instead of pushing on."""
    import random, shutil, subprocess
    if not shutil.which("agent-reach") and run is None:
        raise ProviderError("agent-reach not found. Install it, or use --provider apify.")
    run = run or (lambda u: subprocess.run(["agent-reach", "linkedin", "posts", u, "--limit", str(posts_per_profile)],
                                           capture_output=True, text=True, timeout=600,
                                           env=dict(os.environ, OPENCLI_BROWSER_COMMAND_TIMEOUT="420")))
    rows = []
    for i, u in enumerate(urls):
        res = run(u)
        try:
            doc = json.loads(res.stdout)
        except ValueError:
            raise ProviderError("agent-reach returned no JSON for %s: %s" % (u, (res.stderr or res.stdout)[:200]))
        if not doc.get("ok"):
            err = doc.get("error") or {}
            code = err.get("code", "ERROR")
            if code in ("NEED_LOGIN", "RATE_LIMITED", "PLATFORM_BLOCKED", "NEED_SETUP", "BAD_INPUT") or i == 0:
                raise ProviderError("%s at %s: %s. Stopped after %d profiles. %s" % (code, u, err.get("message", ""), i, err.get("hint") or ""))
            log("skip %s: %s" % (u, err.get("message", code)))
            continue
        got = [it.get("raw") or {} for it in doc.get("items", [])]
        rows.extend(got)
        log("%s: %d posts" % (u, len(got)))
        if i < len(urls) - 1 and delay:
            time.sleep(random.uniform(*delay))
    return rows
