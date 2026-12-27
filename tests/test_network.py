import ctypes

import pytest

from agent import main, network
from agent.network import ETHERNET, WIFI, Route, address_changed

VPN = Route("10.8.0.2", 5, 53, False)
VPN_LIKE_ETHERNET = Route("10.8.0.3", 5, ETHERNET, False)
HOME_WIFI = Route("10.0.0.5", 35, WIFI, True)
HOME_CABLE = Route("10.0.0.6", 25, ETHERNET, True)
PUBLIC = Route("8.8.8.8", 1, WIFI, True)
MOBILE_DATA = Route("10.9.0.2", 1, 243, True)


@pytest.fixture
def lan_ip(monkeypatch):
    """lan_ip() on a laptop with these routes, where Windows uses the first by default."""
    class Socket:
        def __init__(self, *_): pass
        def __enter__(self): return self
        def __exit__(self, *_): pass
        def connect(self, _): pass
        def getsockname(self): return self.ip, 1

    def ask(*routes, default=None):
        Socket.ip = default or routes[0].ip
        monkeypatch.setattr(main.socket, "socket", Socket)
        monkeypatch.setattr(network, "default_routes", lambda: list(routes))
        return main.lan_ip()
    return ask


@pytest.mark.parametrize("vpn", [VPN, VPN_LIKE_ETHERNET, MOBILE_DATA])
def test_a_vpn_does_not_hide_the_home_network(lan_ip, vpn):
    assert lan_ip(vpn, HOME_WIFI) == HOME_WIFI.ip


def test_the_cheapest_real_adapter_wins(lan_ip):
    assert lan_ip(VPN, HOME_WIFI, HOME_CABLE) == HOME_CABLE.ip


@pytest.mark.parametrize("routes", [[VPN], [VPN, PUBLIC], []])
def test_keeps_the_default_route_if_it_cannot_tell(lan_ip, routes):
    assert lan_ip(*routes, default=VPN.ip) == VPN.ip


def test_still_refuses_a_public_address(lan_ip):
    with pytest.raises(SystemExit, match="public"):
        lan_ip(PUBLIC)


def test_no_network_means_no_address(monkeypatch):
    def unreachable(*_):
        raise OSError

    monkeypatch.setattr(network.socket, "socket", unreachable)
    assert network.current_ip() is None


def test_windows_answers_with_the_layout_laze_expects():
    assert ctypes.sizeof(network.AdapterRow) == 1352  # MIB_IF_ROW2
    assert network.AdapterRow.type.offset == 1128 and network.AdapterRow.flags.offset == 1152
    for route in network.default_routes():  # empty when offline
        assert route.ip.count(".") == 3 and 0 < route.kind < 1000


def test_a_changed_address_is_reported_once(tmp_path):
    file = tmp_path / "last-address.txt"
    answers = [address_changed(file, ip) for ip in ("10.0.0.5", "10.0.0.5", "10.0.0.6", "10.0.0.6")]
    assert answers == [False, False, True, False]


@pytest.mark.parametrize("damage", [b"", b"nonsense", b"\xff\xfe\x00", b"10.0.0.4 10.0.0.5", b"\x00\x00"])
def test_a_damaged_address_file_is_replaced_without_a_warning(tmp_path, damage):
    file = tmp_path / "last-address.txt"
    file.write_bytes(damage)
    assert not address_changed(file, "10.0.0.5")
    assert file.read_text() == "10.0.0.5"


def test_an_address_file_that_cannot_be_used_gives_no_warning(tmp_path, monkeypatch):
    folder = tmp_path / "last-address.txt"
    folder.mkdir()
    assert not address_changed(folder, "10.0.0.5")

    def refuse(*_, **__):
        raise PermissionError

    file = tmp_path / "read-only.txt"
    file.write_text("10.0.0.4")
    monkeypatch.setattr(network.Path, "write_text", refuse)
    assert not address_changed(file, "10.0.0.5")  # it would otherwise warn at every start
