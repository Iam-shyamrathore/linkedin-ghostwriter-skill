"""Collect peers' posts by browsing in your own Chrome, the way a person would: open the profile's activity page,
read what is rendered, click "Load more". No API, internal or paid. Runs through OpenCLI's Browser Bridge
extension, so it uses your real Chrome, your home IP and your existing LinkedIn login.

Guardrails borrowed from how outbound tools keep accounts safe (one account, home location, working hours,
daily caps, slow ramp, human pacing, stop on the first warning):
- only between --hours (default 9 to 19 local time)
- at most --daily-cap profiles per day (default 15), counted in data/browse_log.json across runs
- 45 to 120 seconds between profiles, jittered
- stops on login pages, security checkpoints, rate limits or anything that looks like a block
"""
import datetime, json, os, random, re, shutil, subprocess, time

OPENCLI = os.path.expanduser("~/.agent-reach/tools/npm-global/bin/opencli")
STOP = re.compile(r"AUTH|LOGIN|CAPTCHA|CHECKPOINT|RATE|429|999|ACCOUNT_RISK|PLATFORM_BLOCKED", re.I)


class BrowseStop(RuntimeError):
    pass


def opencli_bin():
    return OPENCLI if os.path.exists(OPENCLI) else (shutil.which("opencli") or "opencli")


def chrome_profile():
    """The Chrome profile connected through the OpenCLI extension (your everyday Chrome)."""
    out = subprocess.run([opencli_bin(), "profile", "list"], capture_output=True, text=True, timeout=30).stdout
    ids = re.findall(r"(?m)^\s*(\S+)\s+\S+\s+connected\b", out)
    if not ids:
        raise BrowseStop("No Chrome profile is connected to the OpenCLI extension. Open Chrome with the extension enabled.")
    return ids[0]


def _log_path(data_dir):
    return os.path.join(data_dir, "browse_log.json")


def visited_today(data_dir, today=None):
    p = _log_path(data_dir)
    log = json.load(open(p)) if os.path.exists(p) else {}
    return log.get((today or datetime.date.today()).isoformat(), [])


def _record(data_dir, url):
    p = _log_path(data_dir)
    log = json.load(open(p)) if os.path.exists(p) else {}
    log.setdefault(datetime.date.today().isoformat(), []).append(url)
    os.makedirs(data_dir, exist_ok=True)
    json.dump(log, open(p, "w"), indent=1)


def read_profile(url, limit, profile, timeout=420):
    env = dict(os.environ, OPENCLI_PROFILE=profile, OPENCLI_WINDOW="background", OPENCLI_BROWSER_COMMAND_TIMEOUT=str(timeout))
    r = subprocess.run([opencli_bin(), "linkedin", "posts", "--profile-url", url, "--limit", str(limit), "-f", "json"],
                       capture_output=True, text=True, env=env, timeout=timeout + 60)
    try:
        rows = json.loads(r.stdout)
        if isinstance(rows, list):
            return rows
    except ValueError:
        pass
    return _raise_for(r.stdout, r.stderr)


def _field(text, key):
    """Read one field of OpenCLI's YAML error, including folded `>-` values."""
    m = re.search(r"(?m)^(\s*)%s:[ \t]*(.*)$" % key, text)
    if not m:
        return None
    val = m.group(2).strip()
    if val not in (">-", ">", "|", "|-"):
        return val
    indent, out = len(m.group(1)), []
    for line in text[m.end():].splitlines()[1:]:
        if line.strip() and len(line) - len(line.lstrip()) <= indent:
            break
        out.append(line.strip())
    return " ".join(x for x in out if x)


ATTACH_HINT = ("Chrome will not let OpenCLI attach while another extension injects a frame into the page "
               "(Apollo.io, Loom, Honey, screen recorders). Set that extension's site access to 'On click' "
               "in chrome://extensions, or use --provider agent-reach.")


def _raise_for(stdout, stderr):
    text = (stdout or "") + "\n" + (stderr or "")
    code = _field(text, "code") or "ERROR"
    msg = _field(text, "message") or text.strip()[:200]
    if code == "EMPTY_RESULT":
        return []
    if "attach failed" in msg or "chrome-extension://" in msg:
        # Same for every profile, so stop instead of skipping to the next one.
        raise BrowseStop("ATTACH_FAILED: %s %s" % (msg.split(". Tip")[0], ATTACH_HINT))
    raise BrowseStop("%s: %s" % (code, msg)) if STOP.search(code + " " + msg) else RuntimeError("%s: %s" % (code, msg))


def collect(urls, limit, data_dir="data", daily_cap=15, hours=(9, 19), delay=(45, 120), log=print,
            sleep=time.sleep, now=datetime.datetime.now, reader=read_profile, profile=None):
    h = now().hour
    if not (hours[0] <= h < hours[1]):
        raise BrowseStop("Outside browsing hours (%02d:00 to %02d:00 local). Run again then, or change --hours." % hours)
    done = set(visited_today(data_dir))
    todo = [u for u in urls if u not in done]
    room = max(0, daily_cap - len(done))
    if not room:
        raise BrowseStop("Daily cap of %d profiles reached. The rest continue tomorrow." % daily_cap)
    batch = todo[:room]
    profile = profile or chrome_profile()
    log("Reading %d of %d profiles today in your Chrome (cap %d/day, %d already today)." % (len(batch), len(todo), daily_cap, len(done)))
    rows = []
    for i, u in enumerate(batch):
        try:
            got = reader(u, limit, profile)
        except BrowseStop as e:
            log("STOP at %s: %s. Nothing more will run today; check Chrome yourself." % (u, e))
            break
        except RuntimeError as e:
            log("skip %s: %s" % (u, e))
            continue
        rows.extend(got)
        _record(data_dir, u)
        log("%s: %d posts" % (u, len(got)))
        if i < len(batch) - 1:
            sleep(random.uniform(*delay))
    left = len(todo) - len(batch)
    if left:
        log("%d profiles left for later days (cap)." % left)
    return rows


PATCH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "integrations", "opencli-linkedin-posts-selector.patch")
PATCH_MARKER = "main#workspace"  # present once the scroll-container fix is in


def opencli_root():
    """The installed @jackwener/opencli package directory, found from the opencli binary."""
    p = os.path.realpath(shutil.which(opencli_bin()) or opencli_bin())
    while p and p != os.path.dirname(p):
        pj = os.path.join(p, "package.json")
        if os.path.exists(pj) and '"@jackwener/opencli"' in open(pj, encoding="utf-8").read():
            return p
        p = os.path.dirname(p)
    raise RuntimeError("OpenCLI not found. Install it (npm install -g @jackwener/opencli@1.8.7) or `agent-reach add linkedin`.")


def setup(log=print, run=subprocess.run):
    """Apply the LinkedIn posts patch to the installed OpenCLI, once. Keeps a .orig backup."""
    root = opencli_root()
    target = os.path.join(root, "clis", "linkedin", "posts-core.js")
    if PATCH_MARKER in open(target, encoding="utf-8").read():
        log("OpenCLI LinkedIn patch already applied (%s)." % target)
        return True
    base = ["patch", "-p1", "-N", "-d", root, "-i", PATCH]
    if run(base + ["--dry-run"], capture_output=True, text=True).returncode != 0:
        log("The patch does not fit this OpenCLI version. It was made for 1.8.7; install that one: "
            "npm install -g @jackwener/opencli@1.8.7")
        return False
    run(base + ["-b"], check=True, capture_output=True, text=True)
    log("Patched %s (backup next to it as .orig). Next: `ghostwriter collect --dry-run`." % target)
    return True
