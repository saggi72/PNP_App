"""Tests for the EventBus."""
from __future__ import annotations

import threading
from typing import Any

from pnp_studio.core.events import EventBus


def test_publish_calls_handler_with_payload() -> None:
    bus = EventBus()
    received: list[dict[str, Any]] = []
    bus.subscribe("topic", received.append)
    bus.publish("topic", {"value": 1})
    assert received == [{"value": 1}]


def test_unsubscribe_stops_calls() -> None:
    bus = EventBus()
    received: list[dict[str, Any]] = []
    unsubscribe = bus.subscribe("topic", received.append)
    bus.publish("topic", {"n": 1})
    unsubscribe()
    bus.publish("topic", {"n": 2})
    assert received == [{"n": 1}]


def test_failing_handler_does_not_block_others() -> None:
    bus = EventBus()
    received: list[dict[str, Any]] = []

    def bad_handler(payload: dict[str, Any]) -> None:
        raise RuntimeError("boom")

    bus.subscribe("topic", bad_handler)
    bus.subscribe("topic", received.append)
    bus.publish("topic", {"ok": True})
    assert received == [{"ok": True}]


def test_concurrent_publish_from_four_threads() -> None:
    bus = EventBus()
    counts: list[int] = []
    lock = threading.Lock()

    def handler(payload: dict[str, Any]) -> None:
        with lock:
            counts.append(1)

    bus.subscribe("topic", handler)

    def worker() -> None:
        for i in range(100):
            bus.publish("topic", {"i": i})

    threads = [threading.Thread(target=worker) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert len(counts) == 400


def test_publish_unknown_topic_is_noop() -> None:
    bus = EventBus()
    bus.publish("nobody-listens", {"x": 1})
