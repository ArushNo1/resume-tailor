"""ATS sanity check of a compiled resume PDF: 1 page, real text, section order, name, JD keyword coverage.

    resume-tailor-check <pdf> [--jd posting.md] [--keywords file.txt]
Exit 1 on a hard failure (pages != 1, empty/short text, wrong section order), else 0.
"""
import argparse
import re
import sys
from pathlib import Path

from . import keywords

NAME_WINDOW = 300


MIN_CHARS = 800


def _heading(text, word):
    m = re.search(rf"^\s*{word}\s*$", text, re.I | re.M) or re.search(word, text, re.I)
    return m.start() if m else -1


DEFAULT_ORDER = ("education", "experience", "projects")  # a base resume can set its own `section_order` (base yaml)
REQUIRED = ("education", "experience")


def check(pdf_path, jd_terms=None, order=None, name=None):
    """order: section headings top to bottom (base yaml `section_order`); headings missing from the PDF are skipped,
    except Education and Experience, which every base has.
    name: the owner's last name; when given, a warning if it is not near the top."""
    from pypdf import PdfReader
    reader = PdfReader(str(pdf_path))
    text = "\n".join(p.extract_text() or "" for p in reader.pages)
    errors, warnings = [], []
    if len(reader.pages) != 1:
        errors.append(f"{len(reader.pages)} pages (need exactly 1)")
    if not text.strip():
        errors.append("no extractable text")
    elif len(text) <= MIN_CHARS:
        errors.append(f"only {len(text)} chars of text (need > {MIN_CHARS})")
    order = [h.lower() for h in (order or DEFAULT_ORDER)]
    pos = {h: _heading(text, h) for h in dict.fromkeys(order + list(REQUIRED))}
    found = [pos[h] for h in order if pos[h] >= 0]
    if any(pos[h] < 0 for h in REQUIRED):
        errors.append("Education or Experience heading not found")
    elif found != sorted(found):
        errors.append(f"section order wrong (want {' > '.join(order)}): {pos}")
    name = (name or "").strip().lower() or None
    if name and name not in re.sub(r"\s+", " ", text[:NAME_WINDOW]).lower():
        warnings.append("name not found near the top")
    covered, missing, ratio = keywords.coverage(jd_terms or [], text)
    return {"pdf": str(pdf_path), "pages": len(reader.pages), "chars": len(text), "sections": pos,
            "covered": covered, "missing": missing, "coverage": round(ratio, 3),
            "errors": errors, "warnings": warnings, "ok": not errors}


def main(argv=None):
    p = argparse.ArgumentParser(description="ATS sanity check of a resume PDF")
    p.add_argument("pdf")
    p.add_argument("--jd", help="posting markdown; its top 25 vocabulary terms are checked")
    p.add_argument("--keywords", help="file with one keyword per line")
    p.add_argument("--name", help="last name expected near the top")
    p.add_argument("--order", help="comma-separated section order, e.g. education,projects,experience")
    a = p.parse_args(argv)
    terms = []
    if a.jd:
        terms += keywords.extract(keywords.posting_text(a.jd))[:25]
    if a.keywords:
        terms += [ln.strip() for ln in Path(a.keywords).read_text(encoding="utf-8").splitlines() if ln.strip()]
    r = check(a.pdf, terms, a.order.split(",") if a.order else None, a.name)
    print(f"{'PASS' if r['ok'] else 'FAIL'}  pages={r['pages']}  chars={r['chars']}  coverage={r['coverage']:.2f}")
    for e in r["errors"]:
        print("  error: " + e)
    for w in r["warnings"]:
        print("  warning: " + w)
    if r["missing"]:
        print("  missing: " + ", ".join(r["missing"]))
    return 0 if r["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
