"""Small helpers over a base-resume .tex string (see the format contract in this package's __init__.py)."""
import re

GRAD = re.compile(r"^([ \t]*\\newcommand\{\\graddate\}\{)([^}]*)(\})", re.M)  # not the template's % comment
SKILL_LINE = re.compile(r"^(\s*)\\textbf\{(.+?)\}\{: (.*)\}\s*(?:\\\\)?\s*$")
TECH = re.compile(r"\\resumeProjectHeading\s*\{\\textbf\{[^}]*\}\s*\$\|\$\s*\\emph\{")
LINK = re.compile(r"\\(?:rlink|href)\{[^}]*\}")  # the URL argument only


def untex(s):
    return re.sub(r"\\([&#%_$])", r"\1", s)


def tex_escape(s):
    return re.sub(r"(?<!\\)([&#%_$])", r"\\\1", s)


def get_grad(tex):
    m = GRAD.search(tex)
    return m.group(2) if m else None


def set_grad(tex, date):
    if not GRAD.search(tex):
        raise ValueError("no \\newcommand{\\graddate}{...} line")
    return GRAD.sub(lambda m: m.group(1) + date + m.group(3), tex, count=1)


def split_items(s):
    """Split on commas outside () and {}."""
    out, depth, cur = [], 0, ""
    for ch in s:
        depth += (ch in "({") - (ch in ")}")
        if ch == "," and depth == 0:
            out.append(cur.strip())
            cur = ""
        else:
            cur += ch
    return [x for x in out + [cur.strip()] if x]


def _skill_lines(tex):
    """[(line_start, line_end, match)] for skill lines between % SKILLS-BEGIN and % SKILLS-END."""
    b, e = tex.index("% SKILLS-BEGIN"), tex.index("% SKILLS-END")
    out, pos = [], tex.index("\n", b) + 1
    while pos < e:
        end = tex.find("\n", pos)
        m = SKILL_LINE.match(tex[pos:end])
        if m:
            out.append((pos, end, m))
        pos = end + 1
    return out


def get_skills(tex):
    """[(label, [items])] as written in the .tex (LaTeX-escaped)."""
    return [(m.group(2), split_items(m.group(3))) for _, _, m in _skill_lines(tex)]


def set_skills(tex, rows):
    lines = _skill_lines(tex)
    if len(rows) != len(lines):
        raise ValueError(f"{len(rows)} skill rows for {len(lines)} skill lines")
    for i, ((s, e, m), (label, items)) in reversed(list(enumerate(zip(lines, rows)))):
        sep = " \\\\" if i < len(lines) - 1 else ""
        tex = tex[:s] + f"{m.group(1)}\\textbf{{{label}}}{{: {', '.join(items)}}}{sep}" + tex[e:]
    return tex


def _close(tex, i):
    """Index of the } closing the group whose content starts at i."""
    depth = 1
    while i < len(tex):
        ch = tex[i]
        if ch == "\\":
            i += 2
            continue
        depth += (ch == "{") - (ch == "}")
        if depth == 0:
            return i
        i += 1
    raise ValueError("unbalanced braces")


def _commented(tex, i):
    line = tex[tex.rfind("\n", 0, i) + 1:i]
    return re.search(r"(?<!\\)%", line) is not None


def bullets(tex):
    """[(start, end, content)] of every live \\resumeItem{...}; content excludes the outer braces."""
    out = []
    for m in re.finditer(r"\\resumeItem\{", tex):
        if not _commented(tex, m.start()):
            e = _close(tex, m.end())
            out.append((m.end(), e, tex[m.end():e]))
    return out


def tech_lines(tex):
    """[(start, end, content)] of the \\emph{Tech, Tech} part of each project heading."""
    out = []
    for m in TECH.finditer(tex):
        if not _commented(tex, m.start()):
            e = _close(tex, m.end())
            out.append((m.end(), e, tex[m.end():e]))
    return out


def plain(tex):
    """Crude plain text of the document body, for keyword matching."""
    i = tex.find("\\begin{document}")
    t = tex[i:] if i >= 0 else tex
    t = t.replace("\\graddate", get_grad(tex) or "")
    t = re.sub(r"(?<!\\)%.*", "", t)
    t = t.replace("\\\\", " ").replace("$|$", "|")
    t = LINK.sub(" ", t)  # keep link titles, drop URLs
    t = re.sub(r"\\(?:begin|end|vspace|hspace)\{[^}]*\}(?:\[[^\]]*\])?", " ", t)
    t = untex(t)
    t = re.sub(r"\\[a-zA-Z]+\*?", " ", t)
    t = re.sub(r"[{}$]", " ", t).replace("---", "-").replace("--", "-")
    return re.sub(r"[ \t]+", " ", re.sub(r"\n\s*", "\n", t)).strip()
