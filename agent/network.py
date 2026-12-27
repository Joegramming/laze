"""Ask Windows which adapters lead out of the laptop, to tell real Wi-Fi from a VPN."""
import ctypes
import logging
import socket
from ctypes import wintypes
from ipaddress import ip_address
from pathlib import Path
from typing import NamedTuple

ETHERNET, WIFI = 6, 71  # Windows' numbers for adapter types
BUFFER_TOO_SMALL = 122

iphlpapi = ctypes.WinDLL("iphlpapi")
log = logging.getLogger(__name__)


class Route(NamedTuple):
    ip: str  # the laptop's own address on this adapter
    cost: int  # Windows prefers the lowest
    kind: int
    hardware: bool  # False for VPNs and virtual machines, even if they claim to be Ethernet


class RouteRow(ctypes.Structure):  # MIB_IPFORWARDROW
    _fields_ = [(name, wintypes.DWORD) for name in (
        "dest", "mask", "policy", "next_hop", "adapter", "type", "proto", "age", "next_hop_as",
        "metric1", "metric2", "metric3", "metric4", "metric5")]


class AddressRow(ctypes.Structure):  # MIB_IPADDRROW
    _fields_ = [("ip", ctypes.c_ubyte * 4), ("adapter", wintypes.DWORD), ("mask", wintypes.DWORD),
                ("broadcast", wintypes.DWORD), ("reassembly", wintypes.DWORD),
                ("unused", wintypes.USHORT), ("type", wintypes.USHORT)]


class AdapterRow(ctypes.Structure):  # MIB_IF_ROW2, with the parts Laze doesn't read left unnamed
    _fields_ = [("luid", ctypes.c_uint64), ("index", wintypes.ULONG), ("_1", ctypes.c_ubyte * 1116),
                ("type", wintypes.ULONG), ("_2", ctypes.c_ubyte * 20),
                ("flags", ctypes.c_ubyte), ("_3", ctypes.c_ubyte * 199)]


def _table(read, row: type[ctypes.Structure]) -> list:
    """Read a whole Windows table: a count, then that many rows."""
    size = wintypes.ULONG(0)
    result = BUFFER_TOO_SMALL
    while result == BUFFER_TOO_SMALL:  # the table can grow between two calls
        buffer = ctypes.create_string_buffer(max(size.value, 4))
        result = read(buffer, ctypes.byref(size), False)
    if result:
        return []
    count = wintypes.DWORD.from_buffer(buffer).value
    return list((row * count).from_buffer(buffer, 4)) if count else []


def default_routes() -> list[Route]:
    """Every adapter that leads out of the laptop, with its address."""
    addresses = {}
    for row in _table(iphlpapi.GetIpAddrTable, AddressRow):
        addresses.setdefault(row.adapter, socket.inet_ntoa(bytes(row.ip)))
    routes = []
    for row in _table(iphlpapi.GetIpForwardTable, RouteRow):
        adapter = AdapterRow(index=row.adapter)
        if row.dest == row.mask == 0 and row.adapter in addresses and not iphlpapi.GetIfEntry2(ctypes.byref(adapter)):
            routes.append(Route(addresses[row.adapter], row.metric1, adapter.type, bool(adapter.flags & 1)))
    return routes


def home_ip() -> str | None:
    """The laptop's address on real Wi-Fi or Ethernet. None if Windows shows none."""
    real = [route for route in default_routes()
            if route.hardware and route.kind in (ETHERNET, WIFI) and ip_address(route.ip).is_private]
    return min(real, key=lambda route: route.cost).ip if real else None


def current_ip() -> str | None:
    """The laptop's own address on its Wi-Fi or Ethernet, or else on the network it uses by default. None: no network."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 9))  # UDP: picks a route, sends nothing
            default = s.getsockname()[0]
    except OSError:
        return None
    return home_ip() or default  # with a VPN on, the default is the VPN, which the phone can't reach


def address_changed(file: Path, ip: str) -> bool:
    """Save the laptop's address. True if a different one was saved before. A problem with the file means False."""
    try:
        old = file.read_text(encoding="utf-8").strip()
        ip_address(old)  # anything else is a damaged file
    except (OSError, ValueError):
        old = ip
    try:
        file.write_text(ip, encoding="utf-8")
    except OSError as exc:
        log.warning("couldn't save the laptop's address: %s", exc)
        return False  # else the warning would come back at every start
    return old != ip
