"""Build the Claude App upload ZIP from this repository's skill folder (single source of truth).

The ZIP holds one top-level amw-a1-chart-analysis/ folder with SKILL.md, references/, scripts/ and
requirements.txt. Tests, Codex agent files and caches are left out. Entries have fixed timestamps,
so the same commit always gives the same bytes.

    python plugins/amw-a1-chart-analysis/build_app_zip.py [OUTPUT.zip]
"""
import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SKILL = ROOT/"skills"/"amw-a1-chart-analysis"
INCLUDE = ("SKILL.md","requirements.txt","references","scripts")


def files():
    for name in INCLUDE:
        path = SKILL/name
        found = sorted(p for p in path.rglob("*") if p.is_file()) if path.is_dir() else [path]
        for p in found:
            if "__pycache__" not in p.parts and p.suffix!=".pyc":
                yield p


def build(output):
    output = Path(output)
    output.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(output,"w",zipfile.ZIP_DEFLATED) as z:
        for p in files():
            info = zipfile.ZipInfo("amw-a1-chart-analysis/"+p.relative_to(SKILL).as_posix(),(2026,1,1,0,0,0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644<<16
            z.writestr(info,p.read_bytes())
    with zipfile.ZipFile(output) as z:
        names = z.namelist()
        if z.testzip() is not None or "amw-a1-chart-analysis/SKILL.md" not in names:
            raise SystemExit("ZIP verification failed")
        if {n.split("/")[0] for n in names}!={"amw-a1-chart-analysis"}:
            raise SystemExit("ZIP must have exactly one top-level folder")
    version = json.loads((ROOT/".claude-plugin"/"plugin.json").read_text())["version"]
    return output,len(names),version


if __name__=="__main__":
    path,count,version = build(sys.argv[1] if len(sys.argv)>1 else ROOT/"dist"/"AMW_A1_Claude_App_Skill.zip")
    print(f"{path} ({count} files, v{version})")
