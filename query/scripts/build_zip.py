import zipfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
src = root / "src"
zpath = root / "query-handler.zip"

with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as zf:
    for py in sorted(src.glob("*.py")):
        zf.write(py, py.name)
        print(f"added {py.name}")

print(f"created {zpath} ({zpath.stat().st_size} bytes)")
