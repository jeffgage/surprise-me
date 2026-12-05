# SPDX-FileCopyrightText: 2026 The project-skeleton authors
#
# SPDX-License-Identifier: Apache-2.0

"""Unit tests never reach the network (skeleton-owned, Level 0).

A unit test that silently calls a live, paid API costs money on every run and
fails on every flaky connection. This autouse fixture refuses any connection
or name lookup that leaves the machine. Loopback and Unix sockets still work,
for local test servers. A test that genuinely needs the network carries
``@pytest.mark.integration``, which the default gate (``-m "not integration"``)
excludes.
"""

from __future__ import annotations

import socket
from collections.abc import Iterator
from typing import Any

import pytest

_LOOPBACK = frozenset({"127.0.0.1", "::1", "localhost", ""})


class NetworkBlockedError(RuntimeError):
    """A unit test tried to reach the network."""


def _refuse(host: object) -> NetworkBlockedError:
    return NetworkBlockedError(
        f"a unit test tried to reach {host!r}; mock the call, or mark the test "
        "@pytest.mark.integration"
    )


@pytest.fixture(autouse=True)
def block_network(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
) -> Iterator[None]:
    """Refuse non-loopback connections and lookups for the duration of a unit test."""
    if request.node.get_closest_marker("integration"):
        yield
        return

    real_connect = socket.socket.connect
    real_getaddrinfo = socket.getaddrinfo

    def connect(self: socket.socket, address: Any) -> None:
        if self.family != getattr(socket, "AF_UNIX", None):
            host = address[0] if isinstance(address, tuple) else address
            if host not in _LOOPBACK:
                raise _refuse(host)
        real_connect(self, address)

    def getaddrinfo(host: Any, *args: Any, **kwargs: Any) -> Any:
        if host not in _LOOPBACK and host is not None:
            raise _refuse(host)
        return real_getaddrinfo(host, *args, **kwargs)

    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
    yield
