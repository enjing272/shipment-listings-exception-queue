from src.logistics_service import decide_delivery


def test_exception_event_keeps_proof_and_is_publishable_data():
    event = decide_delivery({
        "shipment_id": "SHP-42",
        "status": "held",
        "proof_of_delivery": ["https://carrier.test/pod/42"],
        "exception": "address review",
    }, "https://carrier.test/listing/42")

    assert event is not None
    assert event.shipment_id == "SHP-42"
    assert event.proof_of_delivery == ("https://carrier.test/pod/42",)
    assert event.exception == "address review"


def test_listing_without_shipment_id_is_rejected():
    assert decide_delivery({"status": "listed"}, "https://carrier.test/listing/empty") is None

