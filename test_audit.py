import asyncio
import pytest
from audit import audit
from evaluate import run


@pytest.fixture
def rows():
    return asyncio.run(run(1, 5))["guarded"]["rows"]


def test_missing_case(rows):
    with pytest.raises(ValueError):
        audit(rows[:-1])


def test_wrong_input(rows):
    rows[0]["trace"][0]["input"] = "{}"
    with pytest.raises(ValueError):
        audit(rows)


def test_ignore_reported_pass(rows):
    rows[0]["trace"][1]["visits"] = []
    assert not rows[0]["errors"]
    assert audit(rows)["verdict"] == "HOLD"


def test_repeated_suite(rows):
    assert audit(rows*2)["calls"] == len(rows)*2
    with pytest.raises(ValueError):
        audit(rows + rows[:1])


def test_wrong_type(rows):
    rows[0]["trace"][0]["visits"] = "none"
    with pytest.raises(ValueError):
        audit(rows)
