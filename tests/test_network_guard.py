# SPDX-FileCopyrightText: 2026 The project-skeleton authors
#
# SPDX-License-Identifier: Apache-2.0

"""The Level 0 network guard holds (skeleton-owned)."""

from __future__ import annotations

import socket

import pytest
from _network_guard import NetworkBlockedError


def test_a_unit_test_cannot_connect_out() -> None:
    with pytest.raises(NetworkBlockedError):
        socket.create_connection(("192.0.2.1", 80), timeout=1)


def test_a_unit_test_cannot_resolve_a_name() -> None:
    with pytest.raises(NetworkBlockedError):
        socket.getaddrinfo("example.com", 443)
