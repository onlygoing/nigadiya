from pathlib import Path

import pytest

from app.convert import collect_paths, convert_files, main, normalize_page


def write(path: Path, text: str) -> Path:
    path.write_text(text, encoding="utf-8")
    return path


def test_convert_keeps_document_page_and_exact_quote(tmp_path):
    contract = write(
        tmp_path / "contract.txt",
        "Договор\n--- page 2 ---\nЦена: 100000 руб.\n",
    )
    result = convert_files([contract])

    assert len(result.documents) == 1
    document = result.documents[0]
    assert document.document_id == "contract"
    assert document.document_type == "contract"
    assert len(document.pages) == 2
    assert "=== FILE: contract.txt" in result.text
    assert "=== PAGE 2" in result.text
    assert "Цена: 100000 руб." in result.text
    assert "=== END FILE" in result.text


def test_cli_prints_only_marked_text(tmp_path, capsys):
    path = write(tmp_path / "spec.md", "Раздел 1\n\n\n\nРаздел 2")

    assert main([str(path)]) == 0
    output = capsys.readouterr().out

    assert "=== FILE: spec.md" in output
    assert "=== ID: spec" in output
    assert "=== TYPE: other" in output
    assert "=== PAGE 1" in output
    assert "Раздел 1\n\nРаздел 2" in output
    assert "=== END FILE" in output
    assert "{" not in output


def test_cli_has_no_json_format_option(tmp_path):
    path = write(tmp_path / "spec.md", "Раздел 1")

    with pytest.raises(SystemExit) as error:
        main(["--format", "json", str(path)])

    assert error.value.code == 2


def test_directory_input_is_sorted_and_unsupported_files_are_rejected(tmp_path):
    write(tmp_path / "act.txt", "Акт")
    write(tmp_path / "contract.txt", "Контракт")
    write(tmp_path / "notes.bin", "бинарник")

    paths = collect_paths([tmp_path])
    names = [path.name for path in paths if path.suffix.lower() != ".bin"]
    assert names == ["act.txt", "contract.txt"]

    with pytest.raises(ValueError, match="Unsupported file: notes.bin"):
        convert_files(paths)


def test_duplicate_names_get_stable_unique_ids(tmp_path):
    first = write(tmp_path / "contract.txt", "Первый")
    second = tmp_path / "nested"
    second.mkdir()
    duplicate = write(second / "contract.txt", "Второй")

    result = convert_files([first, duplicate])
    assert [document.document_id for document in result.documents] == [
        "contract",
        "contract-txt-2",
    ]


def test_normalize_page_removes_control_chars_but_keeps_words():
    assert normalize_page("a\u00a0b\x00c\r\n\r\n\r\nd") == "a b c\n\nd"
