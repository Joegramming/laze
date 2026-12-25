import json
import os

import pytest

from agent.pairing import CODE_LIFETIME_S, Damaged, Pairing, copy_old_list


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


def test_a_cancelled_code_stops_working_but_a_newer_one_does_not(path):
    pairing = Pairing(path)
    old, new = pairing.new_code(), pairing.new_code()
    pairing.cancel_code(old)
    assert pairing.redeem(new)
    code = pairing.new_code()
    pairing.cancel_code(code)
    assert pairing.redeem(code) is None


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


# --- the list from Laze 1.1

def pair(path):
    pairing = Pairing(path)
    return pairing.redeem(pairing.new_code())


@pytest.fixture
def old(tmp_path):
    path = tmp_path / "Roaming" / "devices.json"
    path.parent.mkdir()
    return path


def test_old_pairing_still_works_after_the_copy_even_if_the_folder_exists(old, path):
    _, token = pair(old)
    before = old.read_bytes()
    path.parent.mkdir()
    (path.parent / "laze.log").touch()
    copy_old_list(old, path)
    assert Pairing(path).verify(token)
    assert old.read_bytes() == before


@pytest.mark.parametrize("stops_at", ["fsync", "replace", "note"])
def test_a_copy_that_stops_halfway_is_finished_next_time(old, path, monkeypatch, stops_at):
    _, token = pair(old)

    def stop(*_, **__):
        raise OSError("stopped")

    with monkeypatch.context() as m:
        if stops_at == "note":
            m.setattr(type(old), "write_text", stop)
        else:
            m.setattr(os, stops_at, stop)
        with pytest.raises(OSError):
            copy_old_list(old, path)
    assert not old.with_name("devices.json.copied").exists()
    copy_old_list(old, path)
    assert Pairing(path).verify(token)
    assert old.with_name("devices.json.copied").exists()


@pytest.mark.parametrize("then", ["nothing", "list deleted", "folder deleted", "damaged and reset"])
def test_removed_phones_never_come_back(old, path, then):
    phone, token = pair(old)
    copy_old_list(old, path)
    Pairing(path).remove(phone.number)
    if then == "damaged and reset":
        path.write_text("broken")
        Pairing(path).set_damaged_file_aside()
    elif then != "nothing":
        path.unlink()
        if then == "folder deleted":
            path.parent.rmdir()
    copy_old_list(old, path)
    assert Pairing(path).verify(token) is None


def test_a_newer_list_is_not_replaced_by_the_old_one(old, path):
    _, old_token = pair(old)
    _, new_token = pair(path)
    copy_old_list(old, path)
    assert Pairing(path).verify(new_token) and not Pairing(path).verify(old_token)


def test_a_damaged_old_list_is_copied_as_it_is_and_refuses_everyone(old, path):
    old.write_bytes(b"broken\r\n\xff")
    copy_old_list(old, path)
    assert path.read_bytes() == old.read_bytes() == b"broken\r\n\xff"
    assert Pairing(path).damaged


def test_nothing_to_copy(old, path):
    copy_old_list(old, path)
    assert not path.exists() and list(old.parent.iterdir()) == []
