"""Local public-policy revisions and corrections linked to the exact cited version."""
from datetime import date, datetime

from sqlalchemy import select

from .domain import Banking, SEOUL, require, stamp
from .models import Message, Meta, User

KEY = "published-policy-revisions"


def policy_day():
    return datetime.now(SEOUL).date().isoformat()


def revisions(session):
    store = session.get(Meta, KEY)
    return store.body["items"] if store else []


def merge_revisions(documents, updates):
    docs = {doc["id"]: dict(doc) for doc in documents}
    for update in updates:
        previous = docs.get(update["supersedes"])
        if previous:
            successor = dict(previous)
            previous["until"] = min(previous.get("until", "9999-12-31"), update["effective"])
            successor.update({key: update[key] for key in ("id", "version", "effective", "text")})
            docs[successor["id"]] = successor
    return list(docs.values())


def current_documents(bank):
    from .ai.retrieval import authorized_documents
    return [doc for doc in authorized_documents(bank.role, bank.owner, updates=revisions(bank.s))[1] if doc["scope"] == "public"]


def list_public(bank):
    return [{key: doc[key] for key in ("id", "title", "article", "version", "effective", "text")} for doc in current_documents(bank)]


def scheduled(bank):
    return [{key: item[key] for key in ("id", "supersedes", "effective", "reason")}
            for item in revisions(bank.s) if item.get("noticePending")]


def affected(bank, document_id, effective):
    impacted = []
    for row in bank.s.scalars(select(Message).order_by(Message.sequence)):
        dependency = row.body.get("policyDependency")
        if not dependency or document_id not in dependency["ids"]:
            continue
        if dependency["basis"] == "current" or dependency["asOf"] >= effective:
            impacted.append(row)
    return impacted


def preview(bank, data):
    doc = next((doc for doc in current_documents(bank) if doc["id"] == data["id"]), None)
    require(doc, "현재 적용 중인 공개 가상 문서를 다시 선택해 주세요.", 409)
    require(doc["text"].strip() != data["text"], "기존 문구와 다른 개정 내용을 입력해 주세요.")
    today = policy_day()
    effective = data.get("effective") or today
    try:
        effective = date.fromisoformat(effective).isoformat()
    except ValueError:
        require(False, "올바른 적용일을 입력해 주세요.")
    require(effective >= today and effective < doc.get("until", "9999-12-31"),
            "오늘부터 현재 문서의 적용 종료일 전까지 선택해 주세요.")
    ordinal = doc["version"] + 1
    family, _, _ = doc["id"].rpartition("-v")
    require(family, "개정할 수 있는 버전 문서를 선택해 주세요.")
    identifier = f"{family}-v{ordinal}"
    from .ai.retrieval import corpus
    require(not any(item["id"] == identifier for item in corpus(revisions(bank.s))), "기존 버전과 충돌합니다.", 409)
    update = {"id": identifier, "supersedes": doc["id"], "version": ordinal, "effective": effective,
              "text": data["text"], "reason": data["reason"]}
    return bank.preview("policy-publish-preview",
        {"update": update, "previous": doc, "scheduled": effective > today,
         "affectedCount": len(affected(bank, doc["id"], effective))})


def confirm(bank, data):
    update = data["update"]
    doc = next((doc for doc in current_documents(bank) if doc["id"] == update["supersedes"]), None)
    today = policy_day()
    require(doc == data["previous"] and update["effective"] >= today and data.get("scheduled", False) == (update["effective"] > today),
            "공개 문서 또는 적용일이 바뀌었습니다. 새 미리보기를 확인해 주세요.", 409)
    existing = revisions(bank.s)
    require(not any(item["id"] == update["id"] for item in existing), "같은 버전의 개정이 이미 확정되었습니다.", 409)
    deferred = update["effective"] > today
    impacted = [] if deferred else affected(bank, doc["id"], update["effective"])
    require(deferred or len(impacted) == data["affectedCount"], "영향받는 답변이 바뀌었습니다. 새 미리보기를 확인해 주세요.", 409)
    stored = bank.s.get(Meta, KEY)
    version = {**update, "publishedAt": stamp(), "publishedBy": bank.user.id}
    if deferred:
        version.update(noticePending=True, previous={key: doc[key] for key in ("id", "title", "article", "roles", "scope")})
    if stored:
        stored.body = {"items": [*existing, version]}
    else:
        bank.s.add(Meta(key=KEY, body={"items": [version]}))

    notify_affected(bank, doc, update, impacted)
    return {"documentId": update["id"], "corrected": len(impacted), **({"scheduled": True, "effective": update["effective"]} if deferred else {})}


def notify_affected(bank, doc, update, impacted):
    quote = {key: doc[key] for key in ("title", "article", "roles", "scope")}
    quote.update({key: update[key] for key in ("id", "effective", "version", "text")})
    for original in impacted:
        dependency = original.body["policyDependency"]
        bank.message("공개 가상 문서가 개정되었습니다. 새 문구: " + update["text"], owner=original.audience,
            type="policy-correction", prior=original.id,
            policyDependency={**dependency, "ids": [update["id"]]},
            evidence={**bank.evidence([update["id"]], "공개 문서 개정 · 원문"),
                      "documents": [quote], "previousDocumentId": doc["id"], "reason": update["reason"]})


def activate_due(session):
    stored = session.get(Meta, KEY)
    if not stored:
        return
    items = stored.body["items"]
    today = policy_day()
    due = [item for item in items if item.get("noticePending") and item["effective"] <= today]
    if not due:
        return
    activated = set()
    for update in sorted(due, key=lambda item: item["effective"]):
        bank = Banking(session, session.get(User, update["publishedBy"]))
        previous = update["previous"]
        impacted = affected(bank, previous["id"], update["effective"])
        notify_affected(bank, previous, update, impacted)
        activated.add(update["id"])
    stored.body = {"items": [{**item, "noticePending": False} if item["id"] in activated else item for item in items]}
