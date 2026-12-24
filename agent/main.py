import argparse
import logging
import socket
from ipaddress import IPv4Address

from aiohttp import web

from agent.controllers.windows import WindowsController
from agent.server import LOOPBACK, PORT, create_app


def private_ip(text: str) -> str:
    ip = IPv4Address(text)
    if not ip.is_private or ip.is_loopback or ip.is_unspecified:
        raise ValueError
    return str(ip)


def lan_ip_towards(phone: str) -> str:
    """The laptop's own address on the network that reaches the phone."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.connect((phone, PORT))  # UDP: picks a route, sends nothing
        return s.getsockname()[0]


async def app(lan_ip: str | None, phone: str | None) -> web.Application:
    return create_app(await WindowsController.create(), lan_ip, phone)


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)
    parser = argparse.ArgumentParser(prog="laze")
    # shortcut: trusts the phone by address, replace with pairing in stage 3
    parser.add_argument("--phone", type=private_ip, metavar="IP",
                        help="open Laze to the network, for this phone only")
    phone = parser.parse_args().phone
    lan_ip = lan_ip_towards(phone) if phone else None
    web.run_app(app(lan_ip, phone), port=PORT, host=[LOOPBACK, lan_ip] if lan_ip else LOOPBACK)
