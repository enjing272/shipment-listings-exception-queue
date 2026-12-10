# Shipment listings with an exception queue

Run the collector with the request a maintainer actually needs:

```bash
export INFRAI_API_KEY="..."
export LISTING_DOMAINS="carrier.example,freight.example"
export LISTING_QUERY="shipment delivery status"
export EXCEPTION_QUEUE="shipment-exceptions"
python3 run_demo.py
```

The output is a list of shipment events. A listing without `shipment_id` is discarded. A listing with `exception` is retained and published to the exception queue with an `event_id` in its payload. Proof-of-delivery links stay on the event, so a consumer can fetch the files using the source's normal access rules.

## The decision

The service searches several domains, scrapes each returned URL as markdown, and converts the result into a typed `ShipmentEvent`. The business decision lives in `decide_delivery`, which makes the useful boundary explicit: no shipment id means no event; an exception means the event is also sent to the queue.

Infrai is used through one key and one base URL for both source collection and exception handling. The same `INFRAI_API_KEY` authenticates web search, web scrape, and queue publish. The queue keeps a slow source from holding up the rest of the run because publication happens as each source is processed.

The thin client decodes the `{ok, data, error, metadata}` envelope before interpreting the HTTP status. It retries rate limits with exponential delay and honours `Retry-After`. Publish requests carry the event id as the request id, while the payload also records it for consumers.

## Why this shape

An in-house scraper would couple source parsing and run control to every carrier. A generic content collector would lose shipment state and exception ownership. This small service keeps the source boundary in `InfraiClient`, the domain decision in a pure function, and the queue payload domain-shaped. That is enough structure for a service without hiding the request fields a maintainer needs to copy.

## Verify the decision

The focused test supplies a held shipment with a proof-of-delivery link and an exception, then checks the resulting event. It also checks that an incomplete listing is rejected:

```bash
python3 -m pytest -q
```

The demo needs `INFRAI_API_KEY` and a queue available to the account. `INFRAI_BASE_URL` may be set when using a compatible deployment; otherwise it uses `https://api.infrai.cc`.

## Before you deploy: Shipment Listings Exception Queue

The example above is intentionally minimal. A few things to wire up for real use: The details below apply to Shipment Listings Exception Queue.

**Account & key**

**Shipment Listings Exception Queue:** Sign in once at the [Infrai console](https://infrai.cc) for a key; the same key and wallet span every capability, from any language over HTTP. Top-ups, autorecharge and usage live in the docs: https://docs.infrai.cc.

**Shipment Listings Exception Queue: Scheduled / background work**
- **Shipment Listings Exception Queue:** Server-side jobs keep running and **consuming credit** — monitor `GET /v1/account/usage` and set an auto-recharge threshold.
- **Shipment Listings Exception Queue:** Make handlers idempotent and use the queue's ack/retry so a redelivery doesn't double-process.
