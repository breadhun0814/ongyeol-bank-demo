from test_api import bank, login, ok, post, transfer


def test_alias_search_original_unchanged_and_owned_revision(bank):
    a, b = login(bank), login(bank, username="personal-2")
    row = transfer(bank, a, 1000, "홍길동")
    identifier = "transfer:"+row["id"]
    values = {"id": identifier, "revision": 0, "alias": "이번 달 생활비"}
    assert post(bank, b, "transaction-details", {"id": identifier}).status_code == 404
    assert post(bank, b, "transaction-annotate", values).status_code == 404
    changed = ok(bank, a, "transaction-annotate", values)
    assert changed["revision"] == 1
    assert post(bank, a, "transaction-annotate", values).status_code == 409
    assert ok(bank, a, "receipt", {"id": row["id"]})["recipient"] == "홍길동"
    for name in ["생활비", "홍길동"]:
        entry = ok(bank, a, "ledger-search", {"name": name})["transactions"][0]
        assert entry["name"] == "이번 달 생활비" and entry["originalName"] == "홍길동"
    assert post(bank, a, "transaction-annotate", {**values, "revision": 1, "category": "food"}).status_code == 400
    reset = ok(bank, a, "transaction-annotate", {**values, "revision": 1, "alias": ""})
    assert reset["revision"] == 2
    detail = ok(bank, a, "transaction-details", {"id": identifier})
    assert detail["name"] == "홍길동" and len(detail["changes"]) == 2
    assert ok(bank, a, "state")["balance"] == 3849000


def test_card_reclassification_shared_with_cancel_and_summary(bank):
    token = login(bank)
    p = ok(bank, token, "card-payment-preview", {"merchant": "가상 편의점", "amount": 10000, "category": "other"})
    payment = ok(bank, token, "card-payment-confirm", {"id": p["id"]})
    identifier = "card:"+payment["id"]
    ok(bank, token, "transaction-annotate", {"id": identifier, "revision": 0, "alias": "점심 도시락", "category": "food"})
    summary = ok(bank, token, "financial-summary")
    assert summary["categories"] == {"food": 10000} and summary["cardNet"] == 10000
    p = ok(bank, token, "card-cancel-preview", {"id": payment["id"]})
    ok(bank, token, "card-cancel-confirm", {"id": p["id"]})
    cancelled = ok(bank, token, "transaction-details", {"id": "card-cancel:"+payment["id"]})
    assert cancelled["name"] == "점심 도시락" and cancelled["category"] == "food" and cancelled["annotationRevision"] == 1
    ok(bank, token, "transaction-annotate", {"id": cancelled["id"], "revision": 1, "alias": "", "category": "living"})
    ledger = ok(bank, token, "ledger-search")
    assert len(ledger["transactions"]) == 2 and all(r["category"] == "living" for r in ledger["transactions"])
    assert ok(bank, token, "financial-summary")["categories"] == {"living": 0}
    assert ok(bank, token, "state")["balance"] == 3850000


def test_annotation_rejects_money_and_foreign_fields(bank):
    token = login(bank)
    row = transfer(bank, token)
    values = {"id": "transfer:"+row["id"], "revision": 0, "alias": "표시"}
    for extra in [{"amount": 1}, {"owner": "customer-2"}, {"recipient": "다른 사람"}]:
        assert post(bank, token, "transaction-annotate", {**values, **extra}).status_code == 422
