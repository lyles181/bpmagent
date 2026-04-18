from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parent
SOURCE_PATH = ROOT / "long_form_batches" / "all_long_form_batches.json"
OUTPUT_DIR = ROOT / "long_form_batches" / "txt"


def main() -> None:
    if not SOURCE_PATH.exists():
        raise FileNotFoundError(f"missing source dataset: {SOURCE_PATH}")

    samples = json.loads(SOURCE_PATH.read_text(encoding="utf-8"))
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    for item in samples:
        file_name = f"{item['id']}.txt"
        path = OUTPUT_DIR / file_name
        path.write_text(item["content"].strip() + "\n", encoding="utf-8")
        print(f"wrote {path}")


if __name__ == "__main__":
    main()
