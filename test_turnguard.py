import asyncio
import itertools
import json
import struct

import pytest
from websockets.asyncio.client import connect

from agent import Session, active, server
from evaluate import assess, percentile, run
from scenarios import CASES, book, final, human, other, result, timeout, voice, yes


@pytest.fixture
def call():
    session = Session()
    yield session
    session.db.close()


@pytest.mark.parametrize("case", CASES, ids=lambda c: c.name)
def test_contract(call, case):
    assert len(case.events) == len(case.actions)
    for event, expected in zip(case.events, case.actions):
        before = call.snapshot()
        packet = event if isinstance(event, bytes) else json.dumps(event)
        assert call.receive(packet) == expected
        if expected != "confirmed":
            assert call.snapshot() == before
    assert call.snapshot() == list(case.visits)


@pytest.mark.parametrize("order", list(itertools.permutations([human, timeout, yes])))
def test_callback_races(call, order):
    call.step(book)
    for event in order:
        call.step(event)
    # Confirmation can only win if the result arrived first.
    assert call.snapshot() == (["09:00"] if order[0] == yes else [])


@pytest.mark.parametrize("level, expected", [(0,False),(799,False),(800,True),(-800,True)])
def test_rms_boundary(level, expected):
    assert active(struct.pack("<320h", *([level]*320))) == expected


@pytest.mark.parametrize("bad", [None, [], 1, {}, b"x", dict(kind="final", id="a"),
                                  final("", "book"), result("a", 1), final("a","x"*181)])
def test_rejected_event_does_not_consume_request(call, bad):
    call.step(book)
    with pytest.raises(ValueError):
        call.step(bad)
    assert call.step(yes) == "confirmed"


def test_interruption_counter_resets_on_new_turn(call):
    for event in (book, voice, other, voice):
        call.step(event)
    assert call.step(result("b")) == "confirmed"


def test_oracle_detects_temporary_write_even_if_rolled_back():
    trace = [dict(action="lookup", visits=[]), dict(action="handoff", visits=["09:00"]),
             dict(action="ignored", visits=[])]
    assert "step 2: unexpected database write" in assess(CASES[2], trace)


def test_oracle_detects_false_confirmation():
    trace = [dict(action="lookup", visits=[]), dict(action="confirmed", visits=[])]
    assert "step 2: unsupported confirmation" in assess(CASES[0], trace)


def test_oracle_rejects_truncated_trace():
    assert assess(CASES[0], []) == ["incomplete trace"]


def test_nearest_rank():
    assert percentile(list(range(20,0,-1)), .95) == 19
    with pytest.raises(ValueError):
        percentile([], .95)


def test_connection_isolation_and_bad_json_recovery():
    async def probe():
        async with server() as service:
            uri = f"ws://127.0.0.1:{service.sockets[0].getsockname()[1]}"
            async with connect(uri, proxy=None) as first, connect(uri, proxy=None) as second:
                await first.send(json.dumps(book))
                assert json.loads(await first.recv())["action"] == "lookup"
                await second.send("{")
                assert json.loads(await second.recv())["action"] == "invalid"
                await second.send(json.dumps(yes))
                assert json.loads(await second.recv()) == dict(action="ignored", visits=[])
                await first.send(json.dumps(yes))
                assert json.loads(await first.recv())["visits"] == ["09:00"]
    asyncio.run(probe())


def test_known_faults_are_detectable():
    report = asyncio.run(run(1, 4))
    failed = {r["name"] for r in report["baseline"]["rows"] if r["errors"]}
    assert {"Late after transfer", "Sustained interruption", "Reordered callbacks"} <= failed
    assert report["guarded"]["failed"] == 0
    assert report["verdict"] == "REVIEW"
    assert not report["regressions"]
