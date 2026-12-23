import pytest

from utils.errors import UserError
from utils.ranges import every_n, parse_groups, parse_pages


def test_groups():
    assert parse_groups("1-3,5,7-9", 9) == [[0, 1, 2], [4], [6, 7, 8]]
    assert parse_groups(" 8- , -2, 4-3 ", 9) == [[7, 8], [0, 1], [3, 2]]
    assert parse_groups("1\u20133", 3) == [[0, 1, 2]]  # en dash from a phone keyboard


def test_pages_keep_order_without_duplicates():
    assert parse_pages("3,1-3", 3) == [2, 0, 1]


@pytest.mark.parametrize("text", ["", " , ", "abc", "0", "4", "1-4", "-", "1--2", "1-2-3", "1 2"])
def test_bad_input(text):
    with pytest.raises(UserError):
        parse_groups(text, 3)


def test_every_n():
    assert every_n(5, 2) == [[0, 1], [2, 3], [4]]
    with pytest.raises(UserError):
        every_n(5, 0)
