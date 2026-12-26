"""CLI: python -m resume_tailor <base.tex> <posting> [--out X.tex] [--config cfg.yaml] [--strategy NAME]."""
import argparse
import json
import sys
from pathlib import Path

import yaml

from .core import tailor


def main(argv=None):
    p = argparse.ArgumentParser(description="Tailor a one-page LaTeX resume to a job posting")
    p.add_argument("resume")
    p.add_argument("posting")
    p.add_argument("--out", default="tailored/resume.tex")
    p.add_argument("--config", help="YAML/JSON file with data-only config keys (vocab, synonyms, prompt, grad_date, ...)")
    p.add_argument("--strategy")
    a = p.parse_args(argv)
    config = yaml.safe_load(Path(a.config).read_text(encoding="utf-8")) if a.config else {}
    if a.strategy:
        config["strategy"] = a.strategy
    r = tailor(a.resume, a.posting, config, a.out)
    print(json.dumps({k: r.get(k) for k in ("ok", "strategy", "coverage_before", "coverage_after", "pdf")}))
    for e in r["edits"]:
        print("  " + e)
    if r.get("compile_error"):
        print(r["compile_error"])
    return 0 if r["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
