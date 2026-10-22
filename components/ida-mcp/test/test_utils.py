import ntpath

import pytest

from ida_mcp import utils


@pytest.mark.parametrize("value", [0, "0", [0], ["0"]])
def test_normalize_list_preserves_address_zero(value):
    assert utils.normalize_list_input(value) == ["0"]


def test_normalize_list_omits_blank_entries_but_keeps_zero():
    assert utils.normalize_list_input([0, None, "", "  ", "0x10"]) == ["0", "0x10"]


@pytest.mark.parametrize("case_sensitive, expected", [(True, []), (False, [{"name": "Main"}])])
def test_pattern_filter_respects_case_on_windows(monkeypatch, case_sensitive, expected):
    monkeypatch.setattr(utils.fnmatch.os.path, "normcase", ntpath.normcase)

    assert utils.pattern_filter([{"name": "Main"}], "name", "main", case_sensitive) == expected


@pytest.mark.parametrize("name", ["name\n", "name\r\n", "name value", "1name"])
def test_identifier_validation_rejects_invalid_suffixes(name):
    assert not utils.is_valid_c_identifier(name)


@pytest.mark.parametrize("name", ["name", "_name_2", "Name"])
def test_identifier_validation_accepts_valid_names(name):
    assert utils.is_valid_c_identifier(name)


@pytest.mark.parametrize("value", [True, False])
def test_address_parser_rejects_booleans(value):
    assert not utils.parse_address(value)["ok"]
