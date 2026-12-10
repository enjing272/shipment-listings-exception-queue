import json
import os

from src.logistics_service import InfraiClient, collect_shipments, serialise


def main() -> None:
    client = InfraiClient()
    domains = [item for item in os.environ.get("LISTING_DOMAINS", "example.com").split(",") if item]
    events = collect_shipments(client, os.environ.get("LISTING_QUERY", "shipment delivery status"), domains, os.environ.get("EXCEPTION_QUEUE", "shipment-exceptions"))
    print(json.dumps(serialise(events), indent=2))


if __name__ == "__main__":
    main()

