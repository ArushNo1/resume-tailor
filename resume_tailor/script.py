"""No-LLM tailoring: grad date, Technical Skills reordered from skills_pool, JD spellings in bullets."""
import re

from . import keywords, texdoc

SLACK = 1.10  # a rebuilt skills line may be at most 10% longer than the base line


def _same(a, b):
    return keywords.norm(a).removesuffix("s") == keywords.norm(b).removesuffix("s")


def _canons(item):
    plain = texdoc.untex(item)
    return {c for *_, c, _ in keywords.find(plain)} | {keywords.canon(plain)}


def rebuild_skills(tex, pool, jd_terms):
    """Each skills line = pool items the JD names (by JD count, JD spelling) + the line's other visible items."""
    order = {c: (i, sp) for i, (c, sp, _) in enumerate(jd_terms)}
    pool = {texdoc.untex(k): v for k, v in (pool or {}).items()}
    body = tex[:tex.index("% SKILLS-BEGIN")] + tex[tex.index("% SKILLS-END"):]
    elsewhere = {c for *_, c, _ in keywords.find(texdoc.plain(body))}  # terms bullets already cover
    rows, log = [], []
    for label, items in texdoc.get_skills(tex):
        cand = pool.get(texdoc.untex(label))
        if not cand:
            rows.append((label, items))
            continue
        hits, used = [], set()  # (jd index, tex text, canonicals in item)
        for it in texdoc.split_items(", ".join(map(str, cand))):  # re-split: a YAML flow list cuts "AWS (EC2, VPC)"
            plain, cs = texdoc.untex(it), _canons(it)
            best = min((order[c][0] for c in cs if c in order), default=None)
            if best is None or cs & used:
                continue
            used |= cs
            sp = order[keywords.canon(plain)][1] if keywords.canon(plain) in order else plain
            # keep the pool's text when it already holds the JD spelling as whole tokens ("MITRE ATT&CK" has "ATT&CK")
            keep = _same(plain, sp) or re.search(rf"(?<!\w){re.escape(keywords.norm(sp))}(?!\w)", keywords.norm(plain))
            hits.append((best, texdoc.tex_escape(plain if keep else sp), cs))
        hits.sort(key=lambda h: h[0])
        rest = [it for it in items if not _canons(it) & used]
        limit = len(", ".join(items)) * SLACK
        while len(", ".join([h[1] for h in hits] + rest)) > limit and rest:
            rest.pop()  # lowest-priority visible item first
        while len(", ".join([h[1] for h in hits] + rest)) > limit and len(hits) > 1:
            # then a JD item: prefer one a bullet already covers, then the lowest JD count
            hits.pop(max(range(len(hits)), key=lambda k: (bool(hits[k][2] & elsewhere), k)))
        new = [h[1] for h in hits] + rest
        if new != items:
            log.append(f"skills {texdoc.untex(label)}: {', '.join(texdoc.untex(i) for i in new)}")
        rows.append((label, new))
    return texdoc.set_skills(tex, rows), log


def swap_spellings(tex, jd_terms):
    """Use the JD's spelling for terms already in bullets / project tech lines. Never touches link URLs."""
    want = {c: sp for c, sp, _ in jd_terms}
    edits, log = [], []
    for s, _, seg in texdoc.bullets(tex) + texdoc.tech_lines(tex):
        urls = [m.span() for m in texdoc.LINK.finditer(seg)]
        for ms, me, c, _ in keywords.find(seg):
            jd, old = want.get(c), texdoc.untex(seg[ms:me])
            if not jd or _same(old, jd) or any(a <= ms < b for a, b in urls):
                continue
            if len(jd) <= 3 and jd.isupper() and len(old) > len(jd):
                continue  # don't collapse a spelled-out term ("machine learning") into an acronym ("ML")
            a, b = set(keywords.norm(old).split()), set(keywords.norm(jd).split())
            if a < b or b < a:
                continue  # "REST" -> "REST API" adds/removes words, not just spelling
            edits.append((s + ms, s + me, texdoc.tex_escape(jd)))
            log.append(f'spelling: "{old}" -> "{jd}"')
    for a, b, new in sorted(edits, reverse=True):
        tex = tex[:a] + new + tex[b:]
    return tex, log


def edit(tex, ctx):
    log = []
    if ctx.get("grad"):
        log.append(f"grad date: {ctx['grad']}")
        tex = texdoc.set_grad(tex, ctx["grad"])
    tex, l1 = rebuild_skills(tex, ctx["base_meta"].get("skills_pool"), ctx["jd_terms"])
    tex, l2 = swap_spellings(tex, ctx["jd_terms"])
    return tex, log + l1 + l2
