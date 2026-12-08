"""End-to-end: build warehouse → reconcile → publish outputs."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs"
OUT.mkdir(parents=True, exist_ok=True)


def main() -> None:
    py = sys.executable
    subprocess.run([py, str(ROOT / "scripts" / "build_warehouse.py")], cwd=str(ROOT), check=True)
    subprocess.run([py, str(ROOT / "scripts" / "run_reconciliation.py")], cwd=str(ROOT), check=True)

    # Promote memo/meta into outputs/
    for name in ("RESEARCH_MEMO.md", "meta.json"):
        src = ROOT / name
        if src.exists():
            shutil.copy2(src, OUT / name)

    # Ensure meta exists even if only root copy was written oddly
    meta_path = OUT / "meta.json"
    if not meta_path.exists() and (ROOT / "meta.json").exists():
        shutil.copy2(ROOT / "meta.json", meta_path)
    if meta_path.exists():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
    else:
        meta = {"project": "01_da_investment_insights", "status": "ok"}
        meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")

    print("DA1 investment insights complete →", OUT)


if __name__ == "__main__":
    main()
