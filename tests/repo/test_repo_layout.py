"""Smoke tests for the repository layout and the test network guard."""

from __future__ import annotations

import importlib
import socket

import pytest

PACKAGES = (
    "platypus_cd",
    "platypus_cd.core",
    "platypus_cd.adapters",
    "platypus_cd.adapters.gitlab_ci",
    "platypus_cd.adapters.helm",
    "platypus_cd.adapters.argocd",
    "platypus_cd.cli",
)


@pytest.mark.parametrize("name", PACKAGES)
def test_package_imports(name: str) -> None:
    module = importlib.import_module(name)
    assert module.__name__ == name


def test_socket_connect_to_loopback_is_blocked() -> None:
    with (
        socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock,
        pytest.raises(RuntimeError, match="network access is blocked"),
    ):
        sock.connect(("127.0.0.1", 9))


def test_create_connection_to_loopback_is_blocked() -> None:
    with pytest.raises(RuntimeError, match="network access is blocked"):
        socket.create_connection(("127.0.0.1", 9), timeout=1)
