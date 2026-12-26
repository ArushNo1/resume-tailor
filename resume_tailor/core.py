"""tailor(): one base resume + one posting -> tailored .tex, PDF and tailor-report.json."""
import json
from pathlib import Path

import yaml

from . import ats, keywords, reword, script, texdoc
from .compile import compile_tex

STRATEGIES = {"script": script.edit, "reword": reword.edit}
TOP = 25  # JD terms that count for coverage; the long tail is mostly noise


def _strategies(config):
    return {**STRATEGIES, **(config.get("strategies") or {})}


def tailor(resume, posting, config=None, out=None):
    """resume: base .tex path (an optional .yaml beside it holds skills_pool / section_order); posting: posting text
    file; out: tailored .tex path (default ./tailored/resume.tex). config (all optional, see __init__.py):
    vocab, synonyms, extra_terms, prompt, llm, llm_model, llm_errors, strategy, strategies, grad_date, compile,
    compile_label, ats, owner_name, category, context. Returns the report dict (also written beside out)."""
    config = dict(config or {})
    keywords.configure(config.get("vocab"), config.get("synonyms"), config.get("extra_terms"))
    resume = Path(resume)
    base_tex = resume.read_text(encoding="utf-8")
    meta_path = resume.with_suffix(".yaml")
    meta = (yaml.safe_load(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else None) or {}
    jd_text = keywords.posting_text(posting)
    jd_terms = keywords.extract(jd_text)[:TOP]
    _, _, before = keywords.coverage(jd_terms, texdoc.plain(base_tex))
    grad = config.get("grad_date")
    strategies = _strategies(config)
    pick = config.get("strategy") or "script"
    name = pick(before) if callable(pick) else pick
    if name not in strategies:
        raise ValueError(f"unknown strategy {name!r}; known: {', '.join(strategies)}")
    out_tex = Path(out or Path("tailored") / "resume.tex").resolve()
    out_tex.parent.mkdir(parents=True, exist_ok=True)
    ctx = {**(config.get("context") or {}), "base_meta": meta, "jd_text": jd_text, "jd_terms": jd_terms,
           "out_path": str(out_tex), "posting_path": str(posting), "grad": grad,
           **{k: config[k] for k in ("llm", "llm_model", "llm_errors", "prompt") if k in config}}
    compile_ = config.get("compile") or compile_tex
    label = config.get("compile_label") or "pdflatex"

    tex, edits = strategies[name](base_tex, ctx)
    out_tex.write_text(tex, encoding="utf-8")
    code, tail = compile_(out_tex)
    if code == 3 and name != "script":  # page overflow: fall back to the edits that can't grow the page much
        edits.append(f"{name}: PDF overflowed 1 page; retried with script")
        name = "script"
        tex, more = strategies[name](base_tex, ctx)
        edits += more
        out_tex.write_text(tex, encoding="utf-8")
        code, tail = compile_(out_tex)
    if code == 3:  # script edits can wrap a line too: fall back to the base text (1 page) + grad date
        edits.append(f"{name}: PDF overflowed 1 page; kept base text" + (", grad date only" if grad else ""))
        tex = texdoc.set_grad(base_tex, grad) if grad else base_tex
        out_tex.write_text(tex, encoding="utf-8")
        code, tail = compile_(out_tex)

    covered, missing, after = keywords.coverage(jd_terms, texdoc.plain(tex))
    pdf, print_pdf = out_tex.with_suffix(".pdf"), out_tex.with_name(out_tex.stem + "-print.pdf")
    check = config.get("ats") or (lambda p, t, order: ats.check(p, t, order, name=config.get("owner_name")))
    result = check(pdf, jd_terms, meta.get("section_order")) if code == 0 and pdf.exists() else None
    report = {"category": config.get("category"), "strategy": name, "grad_date": grad,
              "jd_terms": [{"term": c, "jd_spelling": sp, "count": n} for c, sp, n in jd_terms],
              "coverage_before": round(before, 3), "coverage_after": round(after, 3), "missing": missing,
              "edits": edits, "pdf": str(pdf) if pdf.exists() else None,
              "print_pdf": str(print_pdf) if print_pdf.exists() else None, "ats": result,
              "ok": bool(code == 0 and result and result["ok"])}
    if code != 0:
        report["compile_error"] = f"{label} exit {code}: {tail}"
    (out_tex.parent / "tailor-report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report
