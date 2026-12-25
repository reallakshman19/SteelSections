"""Published app/doc references are deployment-account neutral."""
from pathlib import Path
import re
ROOT=Path(__file__).resolve().parents[1]
def test_no_hardcoded_application_repository_links():
    pattern=re.compile(r"https?://(?:github\.com/[^/\s]+/SteelSections(?:/|\b)|[^/\s]+\.github\.io/SteelSections(?:/|\b))",re.I)
    failures=[]
    for folder in ("web","core","data","docs","agents","scripts",".github"):
        for p in (ROOT/folder).rglob("*"):
            if not p.is_file() or p.suffix.lower() not in {".py",".mjs",".js",".json",".md",".html",".css",".svg",".yaml",".yml",".txt",".csv"}:continue
            if pattern.search(p.read_text(encoding="utf-8",errors="replace")):failures.append(str(p.relative_to(ROOT)))
    assert not failures,failures
def test_structframe_visible_brand_and_favicon():
    html=(ROOT/"web/index.html").read_text()
    assert "<h1>StructFrame Studio</h1>" in html and "structframe-icon.svg" in html
    assert (ROOT/"web/structframe-icon.svg").exists()
