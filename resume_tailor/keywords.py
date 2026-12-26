"""JD keyword extraction and coverage over a fixed vocabulary (data/vocab.yaml + data/synonyms.yaml by default;
swap them with configure()).

Matching rules:
- Case-insensitive, except all-caps spellings of <= 3 chars (C, R, AWS, SQL, C++, C#, ML) which are
  case-sensitive, so "it"/"ids"/"go" in prose don't count.
- Boundaries are lookarounds, not \\b, so C++, C#, .NET, Node.js, CI/CD work: no word char, +, # or . before;
  no word char, + or # after and no ".x" after (so "Node" never matches inside "Node.js").
- Single letters (C, R) also refuse a neighbouring - & ' (C-suite, R&D).
- "Go" and "R" count only in list context, i.e. right after or before a , / or parenthesis
  ("Python, Go, or Rust", "(Go)"). "Golang" always counts as Go.
  shortcut: a capitalised verb at a list edge ("..., Go build it") still matches; upgrade to POS tagging if it bites.
- Spaces and hyphens in a spelling match any run of spaces/hyphens; spellings of >= 4 chars ending in a
  letter also match with a trailing "s". LaTeX escapes (\\& \\# \\% \\_) are tolerated, so .tex source matches too.
- Matches are leftmost-longest and non-overlapping across all terms.
"""
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path

import yaml

DATA = Path(__file__).resolve().parent / "data"
DEFAULTS = {"vocab": (DATA / "vocab.yaml",), "synonyms": (DATA / "synonyms.yaml",), "extra_terms": ()}
_sources = dict(DEFAULTS)
LIST_ONLY = {"Go", "R"}


def configure(vocab=None, synonyms=None, extra_terms=None):
    """Swap the vocabulary (process-wide). vocab / synonyms: lists of YAML paths that REPLACE the generic defaults;
    extra_terms: more plain terms (hyphens read as spaces) minus any vocab file's `skip_skill_tags`. None = default."""
    new = {"vocab": tuple(map(Path, vocab or DEFAULTS["vocab"])),
           "synonyms": tuple(map(Path, synonyms or DEFAULTS["synonyms"])),
           "extra_terms": tuple(extra_terms or ())}
    if new != _sources:
        _sources.update(new)
        _index.cache_clear()


def norm(s):
    return re.sub(r"[\s-]+", " ", re.sub(r"\\([&#%_])", r"\1", s).strip().lower())


def _pattern(s):
    body = r"[\s-]+".join(re.escape(p) for p in re.split(r"[\s-]+", s))
    body = re.sub(r"\\([&#%_])", r"\\\\?\\\1", body)  # tolerate LaTeX escapes: & -> \\?&
    cs = s in LIST_ONLY or (len(s) <= 3 and s.upper() == s and any(c.isalpha() for c in s))
    if not cs and len(s) >= 4 and s[-1].isalpha():
        body += "s?"
    lb, la = r"(?<![\w+#.])", r"(?![\w+#]|\.\w)"
    if len(s) == 1:
        lb, la = r"(?<![\w+#.&'-])", r"(?![\w+#&'-]|\.\w)"
    if s in LIST_ONLY:
        return rf"(?:(?<=[,/(])|(?<=[,/(]\s)){body}{la}|{lb}{body}(?=\s*[,/)])"
    return f"{lb}{body}{la}" if cs else f"(?i:{lb}{body}{la})"


@lru_cache(maxsize=None)
def _index():
    groups = [g for p in _sources["synonyms"] for g in yaml.safe_load(p.read_text(encoding="utf-8")) or []]
    vocab, skip = {}, set()
    for i, p in enumerate(_sources["vocab"]):
        v = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
        skip |= {norm(t) for t in v.pop("skip_skill_tags", [])}
        vocab.update({(i, k): terms for k, terms in v.items()})
    tags = _sources["extra_terms"]
    lookup = {}  # norm(spelling) -> (canonical, display spelling)
    for g in groups:
        for s in g:
            lookup.setdefault(norm(s), (g[0], s))
    for t in [t for terms in vocab.values() for t in terms] + [t.replace("-", " ") for t in tags if norm(t) not in skip]:
        lookup.setdefault(norm(t), (t, t))
    spellings = sorted({d for _, d in lookup.values()}, key=len, reverse=True)  # longest first = leftmost-longest
    return lookup, re.compile("|".join(_pattern(s) for s in spellings))


def _hit(term):
    lookup = _index()[0]
    n = norm(term)
    return lookup.get(n) or (lookup.get(n[:-1]) if n.endswith("s") else None)


def canon(term):
    """Canonical name of a term (its synonym group's first spelling); unknown terms come back unchanged."""
    h = _hit(term)
    return h[0] if h else term


def display(term):
    """The vocabulary's spelling for whatever form of the term was matched (fixes case/plural)."""
    h = _hit(term)
    return h[1] if h else term


def find(text):
    """[(start, end, canonical, display_spelling)] for every vocabulary hit in text."""
    out = []
    for m in _index()[1].finditer(text):
        h = _hit(m.group())
        if h:
            out.append((m.start(), m.end(), *h))
    return out


def extract(text):
    """[(canonical, jd_spelling, count)] sorted by count desc, then first position."""
    seen = {}
    for s, _, c, disp in find(text):
        row = seen.setdefault(c, [0, s, Counter()])
        row[0] += 1
        row[2][disp] += 1
    rows = sorted(seen.items(), key=lambda kv: (-kv[1][0], kv[1][1]))
    return [(c, r[2].most_common(1)[0][0], r[0]) for c, r in rows]


def coverage(jd_terms, resume_text):
    """jd_terms: extract() rows or plain strings. A term is covered if any synonym appears in resume_text.
    Returns (covered, missing, ratio) with canonical names."""
    found = {c for _, _, c, _ in find(resume_text)}
    low = norm(resume_text)
    covered, missing = [], []
    for t in jd_terms:
        term = t[0] if isinstance(t, (tuple, list)) else str(t).strip()
        h = _hit(term)
        ok = h[0] in found if h else norm(term) in low  # unknown terms: plain substring
        (covered if ok else missing).append(h[0] if h else term)
    return covered, missing, (len(covered) / len(jd_terms) if jd_terms else 1.0)


def posting_text(path):
    """Posting file text minus any leading HTML comment header."""
    text = Path(path).read_text(encoding="utf-8", errors="replace")
    text = re.sub(r"https?://\S+", " ", text)  # a link's scheme is not the JD asking for "HTTPS"
    return re.sub(r"\A(?:\s*<!--.*?-->)+\s*", "", text, flags=re.S)
