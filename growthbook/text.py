"""Small text toolkit with no dependencies: tokenizer, BM25 retrieval, TF-IDF keywords, Jaccard."""
import math, re
from collections import Counter

STOP = set("""a about above after again all also am an and any are as at be because been before being below between both but by can
could did do does doing down during each few for from further get got had has have having he her here hers him his how i if in into
is it its just like me more most my no nor not now of off on once only or other our out over own same she should so some such than
that the their them then there these they this those through to too under until up very was we were what when where which while who
whom why will with would you your yours thing things way one two re ve ll don isn it's i'm i've we're don't can't won't didn't
see make made new know want need many much every even still back really people time today year years
never always ever anything everything something nothing someone everyone anyone yourself myself itself
win wins best better good great bad hard easy going go goes went come comes came look looks looking
take takes took give gives gave keep keeps put say says said tell told think thought feel felt try tried
start started stop use used work works worked find found let lets via also yet already ago around
day days week weeks month months first last next big small little lot lots right left free post posts
life thing else become became single much more most that's it's here's what's there's don't i'll you're they're we've you've i'd""".split())


def tokens(text):
    text = re.sub(r"https?://\S+|www\.\S+|\S+\.(?:com|io|ai|in)\b\S*", " ", text.lower())
    return [t for t in (re.sub(r"['\u2019]s$", "", w) for w in re.findall(r"[a-z][a-z0-9'\u2019]+", text)) if t not in STOP and len(t) > 2 and "'" not in t and "\u2019" not in t]


def jaccard(a, b):
    a, b = set(tokens(a)), set(tokens(b))
    return len(a & b) / len(a | b) if a | b else 0.0


class BM25:
    def __init__(self, docs, k1=1.5, b=0.75):
        self.docs = [Counter(tokens(d)) for d in docs]
        self.len = [sum(c.values()) for c in self.docs]
        self.avg = (sum(self.len) / len(self.len)) if self.docs else 1.0
        self.df = Counter()
        for c in self.docs:
            self.df.update(c.keys())
        self.k1, self.b, self.n = k1, b, len(self.docs)

    def scores(self, query):
        q = tokens(query)
        out = []
        for i, c in enumerate(self.docs):
            s = 0.0
            for t in q:
                if t in c:
                    idf = math.log(1 + (self.n - self.df[t] + 0.5) / (self.df[t] + 0.5))
                    f = c[t]
                    s += idf * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * self.len[i] / self.avg))
            out.append(s)
        return out

    def search(self, query, k=5):
        sc = self.scores(query)
        return [(i, s) for i, s in sorted(enumerate(sc), key=lambda x: -x[1])[:k] if s > 0]


def keywords(texts, top=30, min_df=3):
    """Distinctive terms and bigrams by summed TF-IDF. Terms must appear in at least `min_df` posts."""
    docs = []
    for t in texts:
        tk = tokens(t)
        grams = tk + [a + " " + b for a, b in zip(tk, tk[1:])]
        docs.append(Counter(grams))
    df = Counter()
    for d in docs:
        df.update(d.keys())
    n = max(len(docs), 1)
    tot = Counter()
    for d in docs:
        m = sum(d.values()) or 1
        for g, f in d.items():
            if df[g] >= min_df and df[g] < 0.6 * n:
                tot[g] += (f / m) * math.log(n / df[g])
    ranked = [g for g, _ in tot.most_common(top * 3)]
    out = []
    for g in ranked:  # drop unigrams already covered by a chosen bigram
        if " " not in g and any(g in o.split() for o in out if " " in o):
            continue
        out.append(g)
        if len(out) >= top:
            break
    return out
