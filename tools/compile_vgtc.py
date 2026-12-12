"""Compile a VGTC LaTeX folder to PDF with Tectonic and copy the PDF into deliverables/.

Usage: python tools/compile_vgtc.py report/latex storm_toll_report.tex deliverables/Project_Report_StormToll.pdf

Tectonic runs XeTeX, and the official vgtc.cls only knows pdfLaTeX and DVI LaTeX: under XeTeX it would load graphicx with the
dvips driver and accept only .eps figures. The build therefore works on a scratch copy (build/tex_<name>/) whose vgtc.cls gets
one extra branch that loads graphicx with its default driver under XeTeX. The submitted source folder and zip keep the
unmodified class and compile with pdfLaTeX on Overleaf.
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CANDIDATES = [os.environ.get("TECTONIC", ""), ROOT / "tools" / "tectonic" / "tectonic.exe",
              ROOT.parent / "cs366-storm-events-project" / "tools" / "tectonic" / "tectonic.exe"]
TECTONIC = next((Path(c) for c in CANDIDATES if c and Path(c).exists()), None)

src, texname, dest = ROOT / sys.argv[1], sys.argv[2], ROOT / sys.argv[3]
work = ROOT / "build" / f"tex_{Path(texname).stem}"
shutil.rmtree(work, ignore_errors=True)
shutil.copytree(src, work)
cls = work / "vgtc.cls"
s = cls.read_text(encoding="utf-8", errors="ignore")
old_else = "\\else%                                 % else we use pure latex\n  \\ExecuteOptions{dvips}"
old_fi = "  \\DeclareGraphicsExtensions{.eps}     % for pure latex we expect eps files\n\\fi%"
assert old_else in s and old_fi in s, "unexpected vgtc.cls"
s = s.replace(old_else, "\\else\\ifdefined\\XeTeXversion\n  \\RequirePackage{graphicx}\n  \\DeclareGraphicsExtensions{.pdf,.png,.jpg,.jpeg}\n" + old_else, 1)
s = s.replace(old_fi, old_fi[:-2] + "\\fi\\fi%", 1)
cls.write_text(s, encoding="utf-8")

r = subprocess.run([str(TECTONIC), "-X", "compile", "--keep-logs", texname], cwd=work, capture_output=True, text=True)
log = r.stdout + r.stderr
errors = [l for l in log.splitlines() if l.startswith("error")]
over = sorted({l for l in log.splitlines() if "Overfull" in l})
blg = (work / (Path(texname).stem + ".blg"))
bib_err = [l for l in blg.read_text(errors="ignore").splitlines() if "error message" in l] if blg.exists() else []
print("tectonic exit", r.returncode, "| errors:", len(errors), "| overfull boxes:", len(over), "| bibtex:", bib_err or "clean")
for l in errors + over[:8]:
    print("  ", l)
pdf = work / (Path(texname).stem + ".pdf")
if r.returncode == 0 and pdf.exists():
    shutil.copy(pdf, dest)
    print("pdf ->", dest, f"{dest.stat().st_size / 1e6:.1f} MB")
else:
    sys.exit(1)
