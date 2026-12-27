"""Exact CSV matches spanning multiple chunks."""
import sys

import pandas as pd
import pytest

from freq_checker.core import find_duplicates
from freq_checker.io import load_data
from main import main


@pytest.mark.parametrize("size", [1, 2, 10])
def test_cross_chunk_counts(tmp_path, size):
    """Counts and row order must agree even when every row is its own chunk."""
    path = tmp_path / "events.csv"
    path.write_text(
        'Name,City\n" Ada ",Lima\nSam,York\nAda,York\nBOB,LA\n'
        'bob,la\nAda,Lima\nada,LIMA\n'
    )
    columns = ["Name", "City"]
    expected = find_duplicates(load_data(path), columns, ignore_case=True, trim=True)
    chunks = load_data(path, chunksize=size)
    assert iter(chunks) is chunks
    actual = find_duplicates(chunks, columns, ignore_case=True, trim=True)
    pd.testing.assert_frame_equal(actual, expected)
    assert actual["count"].tolist() == [3, 2]


def test_single_column_generator():
    """Column labels may contain spaces, quotes and commas."""
    column = 'Name "in", full'
    frames = (pd.DataFrame({column: values}) for values in [["c", "a"], ["b", "c", "b"]])
    result = find_duplicates(frames, column)
    assert result.to_dict("records") == [
        {column: "b", "count": 2},
        {column: "c", "count": 2},
    ]


def test_empty_and_missing_columns(tmp_path):
    """Preserve empty result types and validation errors."""
    path = tmp_path / "empty.csv"
    path.write_text("name,city\n")
    result = find_duplicates(load_data(path, chunksize=1), "name")
    assert result.empty
    assert list(result) == ["name", "count"]
    pd.testing.assert_frame_equal(result, find_duplicates(load_data(path), "name"))
    with pytest.raises(ValueError, match="missing"):
        find_duplicates(iter([pd.DataFrame({"city": ["Lima"]})]), "missing")


@pytest.mark.parametrize("size", [0, -1])
def test_invalid_chunk_size(tmp_path, size):
    """Reject nonpositive sizes before reading the data."""
    path = tmp_path / "data.csv"
    path.write_text("name\nAlice\n")
    with pytest.raises(ValueError, match="positive"):
        load_data(path, chunksize=size)


def test_no_silent_full_excel_read(tmp_path, monkeypatch):
    """An explicit memory limit must not trigger an eager Excel load."""
    path = tmp_path / "data.xlsx"
    path.touch()
    with pytest.raises(ValueError, match="CSV"):
        load_data(path, chunksize=1)
    monkeypatch.setattr(sys, "argv", ["main.py", str(path), "id", "--chunksize", "2"])
    with pytest.raises(SystemExit) as error:
        main()
    assert error.value.code == 2


@pytest.mark.parametrize("flag", ["--fuzzy", "--phonetic"])
def test_reject_inexact_matches(flag, monkeypatch, capsys):
    """Inexact matches need access to the full input."""
    monkeypatch.setattr(sys, "argv", ["main.py", "input.csv", "id", "--chunksize", "2", flag])
    with pytest.raises(SystemExit) as error:
        main()
    assert error.value.code == 2
    assert "exact" in capsys.readouterr().err


def test_late_parse_error_preserves_output(tmp_path, monkeypatch):
    """Do not export partial duplicates if a later chunk cannot be read."""
    path = tmp_path / "items.csv"
    path.write_text('id,name\n1,A\n1,A\n2,"unfinished\n')
    output = tmp_path / "result.csv"
    output.write_text("previous result")
    args = ["main.py", str(path), "id,name", "--chunksize", "1", "-o", str(output)]
    monkeypatch.setattr(sys, "argv", args)
    with pytest.raises(SystemExit) as error:
        main()
    assert error.value.code == 2
    assert output.read_text() == "previous result"


def test_cli_identifiers(tmp_path, monkeypatch):
    """Keep leading zeros even when the first chunk contains only digits."""
    path = tmp_path / "items.csv"
    path.write_text("id,note\n001,first\n1,second\nother,third\n001,last\n")
    output = tmp_path / "out.csv"
    args = ["main.py", str(path), "id", "-o", str(output)]
    monkeypatch.setattr(sys, "argv", args)
    main()
    expected = output.read_text()
    output.unlink()
    monkeypatch.setattr(sys, "argv", args + ["--chunksize", "2"])
    main()
    assert output.read_text() == expected == "id,count\n001,2\n"
