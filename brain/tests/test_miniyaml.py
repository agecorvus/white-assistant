"""Minimal YAML reader: what it accepts and what it rejects with a clear error."""

import pytest

from white import miniyaml
from white.miniyaml import ErrorYaml, load


def test_empty_is_an_empty_mapping():
    assert load("") == {} and load("# only a comment\n\n") == {}


def test_scalars():
    d = load("a: 1\nb: 2.5\nc: true\nd: false\ne: null\nf: hello world\ng: 'x: y'\nh: \"#no\"")
    assert d == {"a": 1, "b": 2.5, "c": True, "d": False, "e": None,
                 "f": "hello world", "g": "x: y", "h": "#no"}


def test_comments_need_a_leading_space():
    assert load("a: 1 # note\nb: x#y") == {"a": 1, "b": "x#y"}


def test_maps_nested_and_listings():
    d = load("house:\n  lights:\n    - lounge\n    - kitchen\n  mode: night\nempty:\n")
    assert d == {"house": {"lights": ["lounge", "kitchen"], "mode": "night"}, "empty": None}


def test_listings_in_line_and_maps_in_line():
    d = load("a: [1, 'b, c', [2, 3]]\nb: {x: 1, y: two}\nc: []")
    assert d == {"a": [1, "b, c", [2, 3]], "b": {"x": 1, "y": "two"}, "c": []}


def test_list_of_mappings():
    d = load("steps:\n  - name: one\n    value: 1\n  - name: two\n    value: 2\n")
    assert d == {"steps": [{"name": "one", "value": 1}, {"name": "two", "value": 2}]}


def test_tabs_give_an_error_with_the_line():
    with pytest.raises(ErrorYaml, match="line 2"):
        load("a:\n\tb: 1")


def test_missing_two_points():
    with pytest.raises(ErrorYaml, match="missing"):
        load("a: 1\nthis is not a pair")


def test_indentation_unexpected():
    with pytest.raises(ErrorYaml, match="indentation"):
        load("a: 1\n    b: 2")
