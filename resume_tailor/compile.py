"""Default compiler: pdflatex twice in <out dir>/.build, PDF copied beside the .tex. Exit 3 = not exactly 1 page."""
import shutil
import subprocess
from pathlib import Path


def compile_tex(tex_path, engine="pdflatex"):
    """(exit code, output tail). 0 = one-page PDF written next to tex_path; 3 = page count != 1."""
    tex_path = Path(tex_path).resolve()
    build = tex_path.parent / ".build"
    build.mkdir(exist_ok=True)
    cmd = [engine, "-interaction=nonstopmode", "-halt-on-error", f"-output-directory={build}", tex_path.name]
    try:
        for _ in range(2):  # second pass settles references
            r = subprocess.run(cmd, cwd=tex_path.parent, capture_output=True, text=True, timeout=300)
            if r.returncode:
                return r.returncode, (r.stdout + r.stderr)[-1500:]
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, f"{engine}: {type(e).__name__}: {e}"
    built = build / (tex_path.stem + ".pdf")
    if not built.exists():
        return 1, f"{engine} produced no PDF"
    shutil.copyfile(built, tex_path.with_suffix(".pdf"))
    from pypdf import PdfReader
    pages = len(PdfReader(str(built)).pages)
    return (0, f"{pages} page") if pages == 1 else (3, f"{pages} pages (need exactly 1)")
