"""Turn raw scraper output (Apify harvestapi shape, plus a generic CSV/JSON shape) into one schema."""
import csv, json, re
from datetime import datetime

FIELDS = ["id", "url", "author", "author_headline", "text", "date",
          "likes", "comments", "shares", "kind", "n_images"]


def _int(v):
    try:
        return int(v or 0)
    except (TypeError, ValueError):
        return 0


def _kind(p):
    t = str(p.get("type") or "").lower()
    if "repost" in t or p.get("repostedBy") or p.get("resharedPost"):
        return "repost"
    if p.get("document"):
        return "document"
    if p.get("postVideo") or p.get("video"):
        return "video"
    if p.get("poll"):
        return "poll"
    if p.get("article"):
        return "article"
    if p.get("postImages") or p.get("images") or p.get("image"):
        return "image"
    return "text"


def from_apify(p):
    """harvestapi/linkedin-profile-posts item -> normalized row."""
    a = p.get("author") or {}
    e = p.get("engagement") or {}
    posted = p.get("postedAt") or {}
    imgs = p.get("postImages") or p.get("images") or []
    return {
        "id": str(p.get("id") or ""),
        "url": p.get("linkedinUrl") or "",
        "author": a.get("name") or a.get("publicIdentifier") or "",
        "author_headline": a.get("info") or "",
        "text": (p.get("content") or "").strip(),
        "date": posted.get("date") or "",
        "likes": _int(e.get("likes")),
        "comments": _int(e.get("comments")),
        "shares": _int(e.get("shares")),
        "kind": _kind(p),
        "n_images": len(imgs) if isinstance(imgs, list) else 0,
    }


def _count(v):
    """'1.2K' / '3,401' / 2400 -> int. The browser adapter returns what LinkedIn renders."""
    if isinstance(v, (int, float)):
        return int(v)
    m = re.match(r"^\s*([\d.,]+)\s*([kKmM]?)", str(v or ""))
    if not m:
        return 0
    n = float(m.group(1).replace(",", "") or 0)
    return int(n * {"": 1, "k": 1000, "m": 1000000}[m.group(2).lower()])


_TS = re.compile(r"\b(\d+\s*(?:s|m|h|d|w|mo|yr))\s*\u2022\s*(?:Edited\s*\u2022\s*)?(?:Follow\s*)?", re.I)
_TAIL = re.compile(r"((?:\s\d[\d,.]*[kKmM]?){1,3})\s*\u200b?\s*$")


_DEGREE = re.compile(r"\s•\s*(?:1st|2nd|3rd\+?|Following)\b")
_END = re.compile(r"^(.*[.!?…\"”)​:])\s", re.S)
_NAMEISH = re.compile(r"^(?:[A-Z0-9][\w.'’&-]*|of|and|the|for|de|&)(?:\s+(?:[A-Z0-9][\w.'’&-]*|of|and|the|for|de|&)){0,7}$")


def _drop_quote_header(own):
    """Quote post without a '... more': remove the embedded post's header (a person 'Name • 3rd+ title',
    or an organisation name) from the end of the author's own text."""
    own = own.strip()
    d = _DEGREE.search(own)
    if d:  # person: everything from the name onward is header
        head = own[:d.start()]
        m = _END.match(head + " ")
        return m.group(1) if m else re.sub(r"(?:\s*[A-Z][\w.'’-]*){1,4}$", "", head)
    m = _END.match(own + " ")
    if m and m.group(1) != own and _NAMEISH.match(own[len(m.group(1)):].strip()):
        return m.group(1)  # trailing organisation name
    return own


def split_raw_text(raw):
    """LinkedIn's rendered card text: 'Feed post <author> ... <age> \u2022 Follow <body> ... more 2,866 336 217'.
    The trailing numbers are reactions, comments, reposts. Returns (age, body, reactions, comments, reposts, quoted)."""
    t = (raw or "").strip()
    tail = _TAIL.search(t)
    nums = []
    if tail:
        nums = [_count(x) for x in tail.group(1).split()]
        t = t[:tail.start()]
    stamps = list(_TS.finditer(t))
    m = stamps[0] if stamps else None
    age = m.group(1).replace(" ", "") if m else ""
    body = t[m.end():] if m else t
    quoted = len(stamps) > 1
    if quoted:  # quote post: the author's own text ends before the embedded post's header
        own = t[m.end():stamps[1].start()]
        cut = own.find("\u2026 more")
        body = own[:cut] if cut >= 0 else _drop_quote_header(own)
    body = re.sub(r"\s*\u2026\s*more\s*$", "", body).strip()
    nums += [0, 0, 0]
    return age, body, nums[0], nums[1], nums[2], quoted


def from_opencli(r):
    """`opencli linkedin posts` row (browser session, no API) -> normalized row, or None for reposts of others.
    The adapter's own body/count fields are empty on LinkedIn's current layout, so we parse raw_text."""
    raw = r.get("raw_text") or ""
    if re.search(r"\breposted this\b", raw[:160], re.I):
        return None
    age, body, likes, comments, shares, quoted = split_raw_text(raw)
    if not body and r.get("body"):  # the adapter's body field can hold a co-author header, so it is only a fallback
        body = r["body"]
    if r.get("reactions"):
        likes, comments, shares = _count(r.get("reactions")), _count(r.get("comments")), _count(r.get("reposts"))
    url = r.get("url") or ""
    m = re.search(r"(?:activity|ugcPost|share)[-:](\d{8,})", url)
    media = str(r.get("media") or "").lower()
    kind = "text"
    if quoted:
        kind = "quote"
    elif "video" in media:
        kind = "video"
    elif "document" in media or "pdf" in media:
        kind = "document"
    elif media.startswith("image") or (isinstance(r.get("media_urls"), str) and r.get("media_urls")):
        kind = "image"
    return {"id": m.group(1) if m else url, "url": url, "author": re.sub(r"\s*\u2022\s*(?:1st|2nd|3rd\+?|Following)?\s*$", "", r.get("author") or "").strip(),
            "author_headline": "", "text": body, "date": age, "likes": likes, "comments": comments,
            "shares": shares, "kind": kind, "n_images": 0}


def from_generic(r):
    """Any scraper export with common column names (CSV row or JSON object)."""
    def pick(*names, default=""):
        for n in names:
            for k in r:
                if k.lower().replace(" ", "_") == n:
                    return r[k]
        return default
    return {
        "id": str(pick("id", "post_id", "urn", default="")),
        "url": pick("url", "post_url", "linkedinurl", "link"),
        "author": pick("author", "author_name", "name", "profile"),
        "author_headline": pick("author_headline", "headline", "info"),
        "text": str(pick("text", "content", "post_text", "commentary")).strip(),
        "date": str(pick("date", "posted_at", "posted", "published_at")),
        "likes": _int(pick("likes", "reactions", "like_count", "num_likes", default=0)),
        "comments": _int(pick("comments", "comment_count", "num_comments", default=0)),
        "shares": _int(pick("shares", "reposts", "share_count", "num_shares", default=0)),
        "kind": str(pick("kind", "type", "post_type", default="text")).lower() or "text",
        "n_images": _int(pick("n_images", "images", default=0)),
    }


def load_any(path):
    """Read .jsonl/.json (apify or generic) or .csv into normalized rows."""
    rows = []
    if path.endswith(".csv"):
        with open(path, newline="", encoding="utf-8") as f:
            rows = [from_generic(r) for r in csv.DictReader(f)]
    else:
        raw = open(path, encoding="utf-8").read().strip()
        items = [json.loads(l) for l in raw.splitlines()] if path.endswith(".jsonl") else json.loads(raw)
        if isinstance(items, dict):
            items = items.get("items") or items.get("data") or [items]
        for it in items:
            rows.append(from_apify(it) if ("engagement" in it or "postedAt" in it) else from_generic(it))
    return [r for r in rows if r["text"]]


def score(r):
    """Engagement score. Comments and shares are harder to earn than a like."""
    return r["likes"] + 2 * r["comments"] + 3 * r["shares"]
