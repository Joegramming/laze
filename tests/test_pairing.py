import json

import pytest

from agent.pairing import CODE_LIFETIME_S, Damaged, Pairing


@pytest.fixture
def path(tmp_path):
    return tmp_path / "Laze" / "devices.json"


def test_missing_file_means_no_phones(path):
    pairing = Pairing(path)
    assert (pairing.damaged, pairing.phones) == (False, [])
    assert not path.exists()


def test_code_works_once(path):
    pairing = Pairing(path)
    code = pairing.new_code()
    assert pairing.redeem("wrong") is None
    phone, token = pairing.redeem(code)
    assert pairing.verify(token) == phone
    assert pairing.redeem(code) is None
    assert len(pairing.phones) == 1


def test_code_expires(path):
    now = 1000.0
    pairing = Pairing(path, clock=lambda: now)
    code = pairing.new_code()
    now += CODE_LIFETIME_S
    assert pairing.redeem(code) is None


def test_new_code_replaces_the_old_one(path):
    pairing = Pairing(path)
    old, new = pairing.new_code(), pairing.new_code()
    assert pairing.redeem(old) is None
    assert pairing.redeem(new)


def test_no_code_before_one_is_made(path):
    assert Pairing(path).redeem("") is None


def test_pairing_survives_restart_and_file_never_holds_the_token(path):
    pairing = Pairing(path)
    phone, token = pairing.redeem(pairing.new_code())
    assert Pairing(path).verify(token) == phone
    assert token not in path.read_text()


def test_removed_phone_stays_removed_after_restart(path):
    pairing = Pairing(path)
    first, first_token = pairing.redeem(pairing.new_code())
    _, second_token = pairing.redeem(pairing.new_code())
    pairing.remove(first.number)
    for p in (pairing, Pairing(path)):
        assert p.verify(first_token) is None
        assert p.verify(second_token)


ENTRY = {"number": 1, "token_hash": "a" * 64, "paired_at": "2026-12-24T20:00"}


@pytest.mark.parametrize("content", [
    "", "{", "null", "[]", "{}", '{"phones": {}}', '{"phones": ["x"]}', "[" * 200000,
    json.dumps({"phones": [ENTRY, ENTRY]}),
    *(json.dumps({"phones": [ENTRY | bad]}) for bad in [
        {"number": "1"}, {"token_hash": "short"}, {"token_hash": None},
        {"paired_at": "yesterday"}, {"extra": 1}]),
])
def test_damaged_file_refuses_everyone_and_is_not_touched(path, content):
    path.parent.mkdir()
    path.write_text(content)
    pairing = Pairing(path)
    assert (pairing.damaged, pairing.phones) == (True, [])
    with pytest.raises(Damaged):
        pairing.new_code()
    assert pairing.redeem("anything") is None
    assert path.read_text() == content
    assert [f.name for f in path.parent.iterdir()] == ["devices.json"]


def test_damaged_file_is_kept_when_set_aside(path):
    path.parent.mkdir()
    path.write_text("broken")
    pairing = Pairing(path)
    aside = pairing.set_damaged_file_aside()
    assert aside.read_text() == "broken"
    assert pairing.redeem(pairing.new_code())
