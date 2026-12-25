"""Sandbox entrypoint: salin PREDICTED.json dari root repo ke /output.

Grader make.fun menjalankan file ini offline dua kali dan membandingkan
byte /output/PREDICTED.json. Bot live-nya ada di bot.py dan berjalan di
mesin sendiri melawan api.predicted.gg; file ini tidak trading.
"""

import os
import shutil
import sys
from pathlib import Path


def main() -> int:
    bot_dir = Path(os.environ.get("MAKEFUN_BOT_DIR", "/bot"))
    output_dir = Path(os.environ.get("MAKEFUN_OUTPUT_DIR", "/output"))
    source = bot_dir / "PREDICTED.json"
    if not source.is_file():
        # Jalankan lokal dari root repo: PREDICTED.json di samping main.py.
        source = Path(__file__).resolve().parent / "PREDICTED.json"
    output_dir.mkdir(parents=True, exist_ok=True)
    target = output_dir / "PREDICTED.json"
    try:
        shutil.copyfile(source, target)
    except OSError as exc:
        print(f"gagal menyalin {source} -> {target}: {exc}", file=sys.stderr)
        return 1
    os.chmod(target, 0o644)
    print(f"PREDICTED.json tersalin ({target.stat().st_size} byte)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
