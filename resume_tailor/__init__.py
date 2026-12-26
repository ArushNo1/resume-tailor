"""resume_tailor: tailor a one-page LaTeX resume to one job posting. Bring your own resume.

    from resume_tailor import tailor
    report = tailor("base.tex", "posting.md", config=None, out="out/resume.tex")

    python -m resume_tailor base.tex posting.md --out out/resume.tex [--config cfg.yaml] [--strategy script|reword]

Self-contained: relative imports only; needs PyYAML, pypdf and a LaTeX engine (pdflatex) on PATH.

INTERFACE
  in:  resume  base .tex; an optional <base>.yaml beside it holds `skills_pool` ({skills line label: [items]})
               and `section_order` (headings top to bottom, for the ATS check)
       posting plain text / markdown file of the job posting (treated as data; only extracted terms go to an LLM)
       config  optional dict (the CLI reads it from YAML/JSON); every key optional:
         vocab, synonyms  lists of YAML paths that REPLACE data/vocab.yaml, data/synonyms.yaml
         extra_terms      more vocabulary terms (a vocab file's `skip_skill_tags` filters them)
         prompt           reword prompt template with {terms} and {bullets} (default: reword.PROMPT)
         llm              callable(prompt, schema, model=, tag=) -> dict; without it `reword` = `script`
         llm_model, llm_errors   model name passed to llm; exceptions meaning "LLM failed" (default Exception)
         strategy         a strategy name, or callable(coverage_before) -> name (default "script")
         strategies       extra {name: edit(tex, ctx) -> (tex, edit_log)}; they can override the built-ins
         grad_date        text for \\graddate (none = leave the base's date alone)
         compile, compile_label  callable(tex_path) -> (exit code, tail), exit 3 = not 1 page; label for errors
         ats              callable(pdf, jd_terms, section_order) -> dict with "ok"; owner_name for the default
         category         copied into the report; context  extra keys merged into the strategy ctx
  out: <out>.tex, <out>.pdf (+ <out>-print.pdf if the compiler makes one) and tailor-report.json beside them:
       category, strategy, grad_date, jd_terms, coverage_before, coverage_after, missing, edits, pdf, print_pdf,
       ats, ok (+ compile_error)

BASE FORMAT CONTRACT: a `\\newcommand{\\graddate}{...}` line (if grad_date is used); skill lines
`\\textbf{Label}{: a, b} \\\\` between `% SKILLS-BEGIN` / `% SKILLS-END`; bullets are `\\resumeItem{...}`; project
headings `\\resumeProjectHeading{\\textbf{Name} $|$ \\emph{Tech, Tech}}{...}`. Edits are limited to skills lines,
JD spelling swaps, grad date and (reword or custom strategies) bullet wording.
"""
from .core import STRATEGIES, tailor  # noqa: F401
