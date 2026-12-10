"""Small logistics listing collector with an explicit delivery decision."""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Iterable


class InfraiError(RuntimeError):
    def __init__(self, code: str, detail: Any, status: int):
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail
        self.status = status


class InfraiClient:
    def __init__(self, api_key: str | None = None, base_url: str | None = None):
        self.api_key = api_key or os.environ["INFRAI_API_KEY"]
        self.base_url = (base_url or os.environ.get("INFRAI_BASE_URL", "https://api.infrai.cc")).rstrip("/")

    def post(self, path: str, body: dict[str, Any], request_id: str | None = None) -> dict[str, Any]:
        encoded = json.dumps(body).encode("utf-8")
        for attempt in range(4):
            request = urllib.request.Request(
                self.base_url + path,
                data=encoded,
                method="POST",
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                    **({"Idempotency-Key": request_id} if request_id else {}),
                },
            )
            try:
                with urllib.request.urlopen(request, timeout=20) as response:
                    status = response.status
                    raw = response.read().decode("utf-8")
                    retry_after = response.headers.get("Retry-After")
            except urllib.error.HTTPError as exc:
                status = exc.code
                raw = exc.read().decode("utf-8")
                retry_after = exc.headers.get("Retry-After")
            except urllib.error.URLError as exc:
                if attempt == 3:
                    raise RuntimeError(f"Infrai transport failed: {exc.reason}") from exc
                time.sleep(2**attempt)
                continue

            try:
                envelope = json.loads(raw)
            except json.JSONDecodeError as exc:
                if status >= 500 and attempt < 3:
                    time.sleep(2**attempt)
                    continue
                raise RuntimeError("Infrai returned invalid JSON") from exc

            if not envelope.get("ok"):
                error = envelope.get("error") or {}
                raise InfraiError(error.get("code", "REQUEST_REJECTED"), error, status)
            if status == 429 and attempt < 3:
                delay = float(retry_after) if retry_after and retry_after.isdigit() else 2**attempt
                time.sleep(delay)
                continue
            if status >= 500 and attempt < 3:
                time.sleep(2**attempt)
                continue
            return envelope["data"]
        raise RuntimeError("Infrai request did not complete")

    def search(self, query: str, domains: list[str]) -> list[dict[str, Any]]:
        data = self.post("/v1/web/search", {
            "query": query,
            "max_results": 10,
            "include_domains": domains,
            "exclude_domains": [],
        })
        return data if isinstance(data, list) else data.get("results", [])

    def scrape(self, url: str) -> dict[str, Any]:
        return self.post("/v1/web/scrape", {"url": url, "format": "markdown"})

    def publish_exception(self, queue: str, event: dict[str, Any]) -> dict[str, Any]:
        return self.post("/v1/queue/publish", {"queue": queue, "payload": event}, request_id=event["event_id"])


@dataclass(frozen=True)
class ShipmentEvent:
    shipment_id: str
    status: str
    source_url: str
    proof_of_delivery: tuple[str, ...] = ()
    exception: str | None = None


def decide_delivery(listing: dict[str, Any], source_url: str) -> ShipmentEvent | None:
    """Accept only records with a shipment id; retain exception state for operators."""
    shipment_id = str(listing.get("shipment_id", "")).strip()
    if not shipment_id:
        return None
    files = tuple(str(item) for item in listing.get("proof_of_delivery", []))
    return ShipmentEvent(
        shipment_id=shipment_id,
        status=str(listing.get("status", "listed")),
        source_url=source_url,
        proof_of_delivery=files,
        exception=str(listing["exception"]) if listing.get("exception") else None,
    )


def collect_shipments(client: InfraiClient, query: str, domains: list[str], exception_queue: str) -> list[ShipmentEvent]:
    events: list[ShipmentEvent] = []
    for result in client.search(query, domains):
        url = str(result.get("url", ""))
        if not url:
            continue
        listing = client.scrape(url)
        event = decide_delivery(listing, url)
        if event is None:
            continue
        events.append(event)
        if event.exception:
            payload = {"event_id": f"{event.shipment_id}:exception", "shipment_id": event.shipment_id, "status": event.status, "exception": event.exception, "source_url": event.source_url}
            client.publish_exception(exception_queue, payload)
    return events


def serialise(events: Iterable[ShipmentEvent]) -> list[dict[str, Any]]:
    return [event.__dict__ for event in events]

