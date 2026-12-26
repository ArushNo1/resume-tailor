import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from resume_tailor import keywords, reword, script, tailor, texdoc

EX = Path(__file__).resolve().parent.parent / "examples"
# the example resume plus commented-out lines, which every helper must ignore
BASE = (EX / "resume.tex").read_text(encoding="utf-8").replace(
    "\\newcommand{\\graddate}", "% \\newcommand{\\graddate}{commented}\n\\newcommand{\\graddate}", 1).replace(
    "          \\resumeItem{Automated", "          % \\resumeItem{Commented-out bullet with Postgres}\n"
    "          \\resumeItem{Automated", 1)
META = yaml.safe_load((EX / "resume.yaml").read_text(encoding="utf-8"))
needs_latex = pytest.mark.skipif(shutil.which("pdflatex") is None, reason="pdflatex not installed")


@pytest.fixture(autouse=True)
def default_vocabulary():
    keywords.configure()
    yield
    keywords.configure()


def terms(text):
    return {c for c, _, _ in keywords.extract(text)}


def ctx_for(jd, **kw):
    return {"base_meta": META, "jd_text": jd, "jd_terms": keywords.extract(jd), "grad": None, **kw}


def fake_compile(*codes):
    """Compiler stand-in: returns each exit code in turn, writing a PDF file on 0."""
    codes = list(codes)

    def run(tex):
        code = codes.pop(0)
        if code == 0:
            tex.with_suffix(".pdf").write_bytes(b"%PDF")
        return code, "fake"
    return run


# ---------- keywords ----------

def test_extract_symbol_terms():
    t = terms("Know C++, C#, .NET, Node.js and CI/CD; also C.")
    assert {"C++", "C#", ".NET", "Node.js", "CI/CD", "C"} <= t


def test_go_verb_not_matched_but_list_go_is():
    assert "Go" not in terms("Go beyond the basics. You will go far. Experience with Go is a plus.")
    assert "Go" in terms("Languages: Python, Go, Rust")
    assert "Go" in terms("We use Golang daily")


def test_short_terms_need_standalone_case():
    t = terms("R&D team in Washington, D.C. builds JavaScript apps; it is fun")
    assert "R" not in t and "C" not in t and "Java" not in t and "JavaScript" in t


def test_synonyms_map_to_canonical_and_keep_jd_spelling():
    rows = {c: (sp, n) for c, sp, n in keywords.extract("Postgres, Postgres, PostgreSQL; ReactJS; k8s; ML")}
    assert rows["PostgreSQL"] == ("Postgres", 3)
    assert rows["React"][0] == "ReactJS"
    assert "Kubernetes" in rows and "machine learning" in rows


def test_extract_sorted_by_count_then_position():
    rows = keywords.extract("Docker. Python. Python. Rust. Docker. Python.")
    assert [c for c, _, _ in rows] == ["Python", "Docker", "Rust"]


def test_latex_escapes_match():
    assert "MITRE ATT&CK" in terms(r"mapped to MITRE ATT\&CK")
    assert keywords.find(r"ATT\&CK")[0][2] == "MITRE ATT&CK"


def test_plural_and_hyphen_variants():
    t = terms("Build REST APIs with machine-learning models")
    assert {"REST API", "machine learning"} <= t


def test_coverage_synonym_and_strings():
    jd = keywords.extract("Postgres and Kubernetes and Splunk")
    covered, missing, ratio = keywords.coverage(jd, "PostgreSQL and Splunk")
    assert set(covered) == {"PostgreSQL", "Splunk"} and missing == ["Kubernetes"]
    assert ratio == pytest.approx(2 / 3)
    covered, missing, _ = keywords.coverage(["Postgres", "Some Weird Tool"], "postgresql, some weird tool")
    assert covered == ["PostgreSQL", "Some Weird Tool"] and not missing
    assert keywords.coverage([], "x")[2] == 1.0


def test_posting_text_strips_comment_header(tmp_path):
    (tmp_path / "p.md").write_text("<!-- saved from the web -->\n<!-- id: 1 -->\n# Intern\nPython")
    assert keywords.posting_text(tmp_path / "p.md") == "# Intern\nPython"


def test_posting_text_drops_urls_so_https_is_not_a_jd_term(tmp_path):
    keywords.configure(extra_terms=["HTTPS"])
    p = tmp_path / "p.md"
    p.write_text("<!-- h -->\nDetails (https://example.com/x/jobs/1). We use Python and Linux. http://a.b/c\n")
    text = keywords.posting_text(p)
    assert "://" not in text and "Python and Linux" in text
    assert "HTTPS" not in [c for c, _, _ in keywords.extract(text)]
    p.write_text("Experience with HTTP and HTTPS, TLS.")
    assert "HTTPS" in [c for c, _, _ in keywords.extract(keywords.posting_text(p))]


# ---------- texdoc ----------

def test_grad_ignores_template_comment():
    assert texdoc.get_grad(BASE) == "May 2030"
    out = texdoc.set_grad(BASE, "May 2032")
    assert "\\newcommand{\\graddate}{May 2032}" in out and "% \\newcommand{\\graddate}{commented}" in out


def test_skills_parse_and_bullets():
    rows = texdoc.get_skills(BASE)
    assert [l for l, _ in rows] == ["Languages", "Security \\& Tools", "Web"]
    assert "MITRE ATT\\&CK" in rows[1][1]
    bl = [b for *_, b in texdoc.bullets(BASE)]
    assert len(bl) == 6 and not any("Commented-out" in b for b in bl)
    assert texdoc.tech_lines(BASE)[0][2] == "React, Postgres, Docker"
    assert texdoc.set_skills(BASE, rows) == BASE


def test_split_respects_parens():
    assert texdoc.split_items("AWS (EC2, VPC), Docker") == ["AWS (EC2, VPC)", "Docker"]


def test_plain_unescapes_and_drops_urls():
    p = texdoc.plain(BASE)
    assert "MITRE ATT&CK" in p and "github.com" not in p and "May 2030" in p and "\\" not in p


# ---------- script strategy ----------

def pool_canon():
    return {keywords.canon(i) for items in META["skills_pool"].values() for i in items}


def test_skills_rebuild_jd_first_pool_only_and_bounded():
    jd = keywords.extract("SIEM SIEM incident response, Threat Hunting, Kubernetes, Terraform, SQL, Python, CI/CD")
    out, log = script.rebuild_skills(BASE, META["skills_pool"], jd)
    new, old = texdoc.get_skills(out), texdoc.get_skills(BASE)
    for (_, items), (_, base_items) in zip(new, old):
        assert len(", ".join(items)) <= len(", ".join(base_items)) * script.SLACK
        assert {keywords.canon(texdoc.untex(i)) for i in items} <= pool_canon()  # nothing outside the pool
    langs = dict(new)["Languages"]
    assert langs[:2] == ["SQL", "Python"] or langs[:2] == ["Python", "SQL"]
    assert dict(new)["Security \\& Tools"][0] == "SIEM"  # highest JD count first
    assert "Kubernetes" not in out and "Terraform" not in out  # JD terms not in the pool never appear
    assert log


def test_skills_rebuild_escapes_and_uses_jd_spelling():
    pool = {"Security & Tools": ["MITRE ATT&CK", "Splunk"], "Web": ["React", "PostgreSQL"]}
    out, _ = script.rebuild_skills(BASE, pool, keywords.extract("ATT&CK and Postgres and Postgres"))
    rows = dict(texdoc.get_skills(out))
    assert rows["Security \\& Tools"][0] == "MITRE ATT\\&CK"  # plain yaml item written LaTeX-escaped
    assert rows["Web"][0] == "Postgres"


def test_skills_rebuild_rejoins_yaml_split_parens():
    tex = BASE.replace("{: React, PostgreSQL, REST APIs, GitHub Actions}", "{: React, AWS (EC2, VPC), GitHub Actions}")
    pool = yaml.safe_load("Web: [React, AWS (EC2, VPC), GitHub Actions]")  # flow list cuts it into "AWS (EC2" + "VPC)"
    out, _ = script.rebuild_skills(tex, pool, keywords.extract("AWS AWS and React"))
    assert dict(texdoc.get_skills(out))["Web"] == ["AWS (EC2, VPC)", "React", "GitHub Actions"]


def test_skills_trim_drops_jd_items_bullets_already_cover_first():
    # Splunk and SIEM are in bullets; Threat Hunting is not, so it must survive the length trim
    pool = {"Security & Tools": ["Splunk", "SIEM", "Incident Response", "Threat Hunting", "Reverse Engineering"]}
    jd = keywords.extract("Splunk Splunk SIEM SIEM incident response, incident response, threat hunting, Kubernetes")
    out, _ = script.rebuild_skills(BASE, pool, jd)
    items = dict(texdoc.get_skills(out))["Security \\& Tools"]
    assert "Threat Hunting" in items and items[0] == "Splunk"


def test_spelling_swap_skips_word_additions():
    tex = BASE.replace("Postgres-backed REST API", "Postgres-backed REST")
    out, _ = script.swap_spellings(tex, keywords.extract("REST API"))
    assert "Postgres-backed REST in" in out


def test_skills_rebuild_no_jd_match_keeps_line():
    out, log = script.rebuild_skills(BASE, META["skills_pool"], [])
    assert out == BASE and log == []


def test_spelling_swap_skips_urls_and_acronym_collapse():
    tex = BASE.replace("Python, recovering", "machine learning, recovering")
    out, log = script.swap_spellings(tex, keywords.extract("Postgresql, ML, React.js, CI/CD"))
    assert "github.com/example/postgres-api" in out  # URL untouched
    assert "PostgreSQL-backed" in out and "\\emph{React.js, PostgreSQL, Docker}" in out
    assert "CI/CD pipelines" in out and "machine learning, recovering" in out
    assert "Commented-out bullet with Postgres" in out  # commented lines untouched
    assert any("CI-CD" in l for l in log)


def test_script_apply_sets_grad():
    out, log = script.edit(BASE, ctx_for("Python", grad="May 2032"))
    assert texdoc.get_grad(out) == "May 2032" and log[0] == "grad date: May 2032"


# ---------- reword strategy ----------

BUL = ["Built a Splunk dashboard covering 40 hosts", "Wrote rules in \\textbf{Bash}"]


@pytest.mark.parametrize("edit,reason", [
    ({"bullet_index": 5, "old_bullet": "x", "new_bullet": "y"}, "bad bullet_index"),
    ({"bullet_index": 0, "old_bullet": "Built a dashboard", "new_bullet": "SIEM"}, "does not match"),
    ({"bullet_index": 0, "old_bullet": BUL[0], "new_bullet": "Built a Splunk SIEM dashboard covering 400 hosts"}, "numbers"),
    ({"bullet_index": 0, "old_bullet": BUL[0], "new_bullet": "Built a Splunk SIEM dashboard covering hosts"}, "numbers"),
    ({"bullet_index": 0, "old_bullet": BUL[0],
      "new_bullet": "Built a Splunk SIEM dashboard covering 40 hosts across every production site"}, "length"),
    ({"bullet_index": 0, "old_bullet": BUL[0], "new_bullet": "Built a Splunk panel covering 40 hosts"}, "no missing"),
    ({"bullet_index": 1, "old_bullet": BUL[1], "new_bullet": "Wrote SIEM rules in \\textbf{Bash"}, "unbalanced"),
])
def test_reword_validator_rejects(edit, reason):
    assert reason in reword.validate(edit, BUL, ["SIEM"])


def test_reword_validator_accepts():
    e = {"bullet_index": 0, "old_bullet": BUL[0], "new_bullet": "Built a Splunk SIEM dashboard covering 40 hosts"}
    assert reword.validate(e, BUL, ["SIEM"]) is None


def test_reword_applies_valid_edits_only():
    jd = "Kubernetes Kubernetes Terraform threat hunting Ghidra"
    keywords.configure(extra_terms=["Ghidra"])
    bl = [b for *_, b in texdoc.bullets(script.edit(BASE, ctx_for(jd))[0])]
    seen = {}

    def llm(prompt, schema, model, tag):
        seen.update(prompt=prompt, model=model)
        return {"edits": [
            {"bullet_index": 0, "old_bullet": bl[0], "new_bullet": bl[0].replace("with GDB", "with Ghidra and GDB")},
            {"bullet_index": 1, "old_bullet": bl[1], "new_bullet": bl[1].replace("40 hosts", "400 Kubernetes hosts")}]}
    out, log = reword.edit(BASE, ctx_for(jd, llm=llm, llm_model="some-model"))
    assert "with Ghidra and GDB" in out and "covering 40 hosts" in out and "Kubernetes" not in out
    assert seen["model"] == "some-model" and any("numbers changed" in entry for entry in log)


def test_reword_keeps_script_result_without_or_after_a_failed_llm():
    jd = "Kubernetes Terraform Rust Kafka"
    want = script.edit(BASE, ctx_for(jd))[0]

    def broken(*a, **k):
        raise RuntimeError("quota")
    for ctx, why in ((ctx_for(jd), "no LLM"), (ctx_for(jd, llm=broken), "quota")):
        out, log = reword.edit(BASE, ctx)
        assert out == want and why in log[-1]


# ---------- tailor() ----------

def test_overflow_falls_back_to_the_base_text(tmp_path):
    r = tailor(EX / "resume.tex", EX / "posting.md",
               {"compile": fake_compile(3, 0), "ats": lambda *a: {"ok": True}}, tmp_path / "r.tex")
    assert r["ok"] and "kept base text" in r["edits"][-1]
    assert (tmp_path / "r.tex").read_text() == (EX / "resume.tex").read_text()


def test_compile_failure_is_reported(tmp_path):
    r = tailor(EX / "resume.tex", EX / "posting.md", {"compile": fake_compile(1)}, tmp_path / "r.tex")
    assert not r["ok"] and "exit 1" in r["compile_error"]


def test_unknown_strategy(tmp_path):
    with pytest.raises(ValueError, match="unknown strategy"):
        tailor(EX / "resume.tex", EX / "posting.md", {"strategy": "nope"}, tmp_path / "r.tex")


def test_vocab_and_prompt_can_be_replaced(tmp_path):
    (tmp_path / "v.yaml").write_text("x: [Quuxlang]\n")
    (tmp_path / "p.md").write_text("Quuxlang Quuxlang and Quuxlang.")
    seen = []
    r = tailor(EX / "resume.tex", tmp_path / "p.md", {
        "vocab": [tmp_path / "v.yaml"], "strategy": "reword", "prompt": "MINE {terms} | {bullets}",
        "llm": lambda prompt, schema, model, tag: seen.append(prompt) or {"edits": []},
        "compile": fake_compile(1)}, tmp_path / "r.tex")
    assert [t["term"] for t in r["jd_terms"]] == ["Quuxlang"] and seen[0].startswith("MINE Quuxlang")


@needs_latex
def test_cli_builds_a_one_page_pdf(tmp_path):
    r = subprocess.run([sys.executable, "-m", "resume_tailor", str(EX / "resume.tex"), str(EX / "posting.md"),
                        "--out", str(tmp_path / "r.tex")], capture_output=True, text=True, cwd=EX.parent)
    assert r.returncode == 0, r.stdout + r.stderr
    rep = json.loads((tmp_path / "tailor-report.json").read_text())
    assert rep["ats"]["pages"] == 1 and Path(rep["pdf"]).exists()
    assert rep["coverage_after"] > rep["coverage_before"]
