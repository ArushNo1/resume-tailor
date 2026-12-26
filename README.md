# resume-tailor

Tailor a one-page LaTeX resume to a job posting, without inventing skills.

Give it your resume and the text of a posting. It finds the terms the posting asks for, moves the matching skills you
already have to the front, switches your bullets to the posting's spelling ("Postgres" to "PostgreSQL"), compiles the
PDF and checks that it is one page with text an applicant tracking system can read. A JSON report lists every edit
and the terms you are still missing.

The default mode uses no AI model and no network. The same input always gives the same resume.

## Try it

Needs Python 3.10+ and `pdflatex` (TeX Live, MacTeX or MiKTeX).

```bash
git clone https://github.com/ArushNo1/resume-tailor.git
cd resume-tailor
pip install -e .
resume-tailor examples/resume.tex examples/posting.md --out out/resume.tex
```

Output for the made-up resume and posting in [`examples/`](examples):

```
{"ok": true, "strategy": "script", "coverage_before": 0.571, "coverage_after": 0.714, "pdf": ".../out/resume.pdf"}
  skills Languages: Python, SQL, Bash, C++
  skills Security & Tools: Incident Response, Threat Hunting, SIEM, Splunk
  skills Web: PostgreSQL, React.js, CI/CD, REST APIs
  spelling: "Postgres" -> "PostgreSQL"
  spelling: "React" -> "React.js"
  spelling: "CI-CD" -> "CI/CD"
  ...
```

Coverage is the share of the posting's terms that appear in the resume. Here it went from 8 of 14 to 10 of 14. The
other four (MySQL, Kubernetes, Terraform, Go) are listed under `missing` in `out/tailor-report.json`. They aren't in
this person's skills list, so they were not added.

## What it will and won't change

- **Skills lines** only ever contain items from your current line or your own `skills_pool`. Each line stays within 10%
  of its original length, so lower-priority items can drop off.
- **Bullets** only get spelling swaps between names for the same thing. Link URLs are left alone.
- **One page, always checked.** If the edits push the resume onto a second page, it goes back to your original text.
- **Your original file is never modified.** Results go to `--out`.

## Your own resume

The tailor finds its way around the `.tex` by a few markers. [`examples/resume.tex`](examples/resume.tex) has all of
them and is a good starting point.

| Part | Format |
|---|---|
| Skills | lines like `\textbf{Languages}{: Python, Bash} \\` between `% SKILLS-BEGIN` and `% SKILLS-END` comments |
| Bullets | `\resumeItem{...}` |
| Projects | `\resumeProjectHeading{\textbf{Name} $\|$ \emph{Tech, Tech}}{...}` |
| Sections | `Education` and `Experience` headings are required |

Put a `.yaml` file with the same name beside the resume to list everything you can honestly claim:

```yaml
skills_pool:
  Languages: [Python, Bash, C++, Java, SQL]
section_order: [education, experience, projects]
```

Without a `skills_pool`, only spelling swaps are made.

## From Python

```python
from resume_tailor import tailor

report = tailor("resume.tex", "posting.md", out="out/resume.tex")
print(report["coverage_after"], report["missing"])
```

The optional third argument is a config dict. It can replace the vocabulary, synonyms, compiler or PDF check, or add
your own strategy. The full list is in [`resume_tailor/__init__.py`](resume_tailor/__init__.py). The command line
reads the plain-data options from `--config file.yaml`.

### Rewording bullets with a language model

The `reword` strategy runs the normal edits first. If coverage is still under 75%, it asks a model for up to three
small bullet changes. You supply the model as a function, so any provider works:

```python
def ask(prompt, schema, model=None, tag=None):
    ...  # call your model; return a dict matching the JSON schema

tailor("resume.tex", "posting.md", {"strategy": "reword", "llm": ask}, "out/resume.tex")
```

Code checks every suggestion and rejects it if it changes a number, moves the length by more than 25 characters, adds no
missing term or breaks the LaTeX. Those checks can't tell whether a new term is true of your work, so read the
`edits` list before you send the resume. Only the extracted terms and your bullets go to the model, not the posting.

`reword` needs that function, so from the command line it gives the same result as the default mode.

## Check a PDF

```bash
resume-tailor-check out/resume.pdf --jd examples/posting.md
```

This checks page count, readable text, section order and keyword coverage. It is a basic sanity check, not a copy of
any company's screening software.

## Limits

- It matches a fixed list of mostly software, data and security terms ([`vocab.yaml`](resume_tailor/data/vocab.yaml),
  [`synonyms.yaml`](resume_tailor/data/synonyms.yaml)). For other fields, pass your own list.
- It reads a posting saved as text or Markdown, not a URL.

## Tests

```bash
pip install -e '.[dev]'
python -m pytest -q
```

## Credits

The example resume's layout is based on [Jake Gutierrez's resume template](https://github.com/jakegut/resume) (MIT).

## License

[MIT](LICENSE)
