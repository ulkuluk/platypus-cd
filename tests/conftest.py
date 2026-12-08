"""Shared pytest configuration.

Network guard (K-T12): every test runs with Python-level network access
blocked. ``socket.socket.connect``, ``socket.socket.connect_ex``, and
``socket.create_connection`` raise ``NetworkAccessBlockedError`` for AF_INET
and AF_INET6 sockets, including loopback. Other families such as AF_UNIX are
left alone.

Hypothesis: the ``ci`` profile is registered and loaded here for every run.
"""

from __future__ import annotations

import socket
from collections.abc import Iterator

import pytest
from hypothesis import settings

# Hypothesis profile ``ci`` (design engine-cli, K-T5): at least 100 examples,
# derandomized so CI runs repeat exactly, no per-example deadline. Loaded for
# every run, local and CI alike.
settings.register_profile("ci", max_examples=100, derandomize=True, deadline=None)
settings.load_profile("ci")

_BLOCKED_FAMILIES = frozenset({socket.AF_INET, socket.AF_INET6})


class NetworkAccessBlockedError(RuntimeError):
    """Raised when test code tries to open a network connection."""


def _blocked(address: object) -> NetworkAccessBlockedError:
    return NetworkAccessBlockedError(
        f"network access is blocked during tests (attempted connection to {address!r})"
    )


_original_connect = socket.socket.connect
_original_connect_ex = socket.socket.connect_ex


def _guarded_connect(self: socket.socket, address: object) -> None:
    if self.family in _BLOCKED_FAMILIES:
        raise _blocked(address)
    return _original_connect(self, address)


def _guarded_connect_ex(self: socket.socket, address: object) -> int:
    if self.family in _BLOCKED_FAMILIES:
        raise _blocked(address)
    return _original_connect_ex(self, address)


def _guarded_create_connection(
    address: object, *args: object, **kwargs: object
) -> socket.socket:
    raise _blocked(address)


@pytest.fixture(autouse=True, scope="session")
def _block_network() -> Iterator[None]:
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(socket.socket, "connect", _guarded_connect)
        mp.setattr(socket.socket, "connect_ex", _guarded_connect_ex)
        mp.setattr(socket, "create_connection", _guarded_create_connection)
        yield
