import os
import sys

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from actions.slices import parse_slices, split_hosts

HOSTS_50 = [f"eap{n:04d}.infet.ejpd.admin.ch" for n in range(50)]


def test_split_50_hosts_in_5_slices_gives_10_each():
    chunks = split_hosts(HOSTS_50, 5)
    assert len(chunks) == 5
    assert [len(c) for c in chunks] == [10] * 5


def test_split_50_hosts_in_10_slices_gives_5_each():
    chunks = split_hosts(HOSTS_50, 10)
    assert len(chunks) == 10
    assert [len(c) for c in chunks] == [5] * 10


def test_split_keeps_every_host_exactly_once_in_order():
    chunks = split_hosts(HOSTS_50, 7)
    assert [h for c in chunks for h in c] == HOSTS_50


def test_split_uneven_gives_larger_chunks_first():
    chunks = split_hosts(HOSTS_50, 3)
    assert [len(c) for c in chunks] == [17, 17, 16]


def test_one_slice_contains_all_hosts():
    assert split_hosts(HOSTS_50, 1) == [HOSTS_50]


def test_slices_equal_to_host_count_gives_one_host_each():
    chunks = split_hosts(HOSTS_50[:4], 4)
    assert chunks == [[HOSTS_50[0]], [HOSTS_50[1]], [HOSTS_50[2]], [HOSTS_50[3]]]


def test_more_slices_than_hosts_is_rejected():
    with pytest.raises(ValueError, match="must not be greater than the number of hosts"):
        split_hosts(HOSTS_50[:3], 4)


@pytest.mark.parametrize("slices", [0, -1])
def test_split_rejects_less_than_one_slice(slices):
    with pytest.raises(ValueError):
        split_hosts(HOSTS_50, slices)


@pytest.mark.parametrize("value, expected", [
    (None, 1),
    ("", 1),
    ("   ", 1),
    (1, 1),
    (5, 5),
    ("5", 5),
    (" 10 ", 10),
    (5.0, 5),
])
def test_parse_slices_accepts_whole_numbers(value, expected):
    assert parse_slices(value) == expected


@pytest.mark.parametrize("value", [0, -2, 2.5, "abc", "5.5", True, False, [], {}])
def test_parse_slices_rejects_invalid_values(value):
    with pytest.raises(ValueError, match="slices must be an integer >= 1"):
        parse_slices(value)
