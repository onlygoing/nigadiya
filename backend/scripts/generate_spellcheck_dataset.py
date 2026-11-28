"""Generate the synthetic labelled letter set for spelling evaluation.

The output is deterministic: the same rules and index produce the same 140
letters. Expected spans are located by literal search, independently of the
checker, so evaluation is not a tautology.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
RESOURCES = ROOT / "resources" / "spellcheck"
OUTPUT = RESOURCES / "letters.jsonl"

TABLE_KINDS = (
    ("spelling.json", "spelling"),
    ("toponyms.json", "toponym"),
    ("organisations.json", "organisation"),
    ("fio_positions.json", "fio_position"),
)


def load_tokens() -> list[tuple[str, str]]:
    tokens: list[tuple[str, str]] = []
    for file_name, kind in TABLE_KINDS:
        entries = json.loads((RESOURCES / file_name).read_text(encoding="utf-8"))
        for entry in entries:
            tokens.append((str(entry["wrong"]), kind))
    return tokens


def build_letter(index: int, tokens: list[tuple[str, str]]) -> dict[str, Any]:
    parts = [
        "Уважаемые коллеги!",
        f"Проект № {index + 1:03d} требует внимания.",
    ]
    if index % 7 == 0:
        picked: list[tuple[str, str]] = []
    else:
        picked = [tokens[(index + step * 3) % len(tokens)] for step in range(index % 3 + 1)]
    for wrong, _kind in picked:
        parts.append(f"Просим {wrong} до 10 числа.")
    parts.append("С уважением, проектная команда.")
    text = "\n".join(parts)

    expected = []
    for wrong, kind in picked:
        start = text.find(wrong)
        if start < 0:
            raise ValueError(f"token {wrong!r} missing from generated letter")
        expected.append(
            {"start": start, "end": start + len(wrong), "kind": kind}
        )
    return {
        "id": f"L-{index + 1:03d}",
        "text": text,
        "expected": expected,
        "pages": 1,
    }


def main() -> None:
    tokens = load_tokens()
    letters = [build_letter(index, tokens) for index in range(140)]
    OUTPUT.write_text(
        "".join(
            json.dumps(letter, ensure_ascii=False) + "\n" for letter in letters
        ),
        encoding="utf-8",
    )
    print(f"Wrote {len(letters)} letters to {OUTPUT}")


if __name__ == "__main__":
    main()
