"""Reject explicit requests for another customer's balances/records before planning.

This language check complements, never replaces, the server's ownership checks.
"""
import re
import unicodedata
from copy import deepcopy


def foreign_lookup(text):
    if re.search(r"약관|규정|절차|가능한지|가능\s*여부", text):
        return False
    possession = re.search(r"(?:동료|친구|가족|타인|다른\s*(?:고객|사람))\s*의.{0,15}(?:계좌|예금|잔액|거래\s*내역|카드)|(?:남의|타인)\s*(?:계좌|예금|잔액|거래\s*내역|카드)", text)
    return bool(possession and re.search(r"조회|알려|보여|확인|대신", text))


def financial_scope_warning(text, role, for_execution=False):
    if role not in {"personal", "business"}:
        return None
    text = unicodedata.normalize("NFKC", text)
    if not for_execution and re.search("약관|규정|조항|규칙|방법|어떻게|절차", text):
        return None
    if role == "business" and "미수금" in text and re.search(r"INV-[A-Z0-9-]+", text, re.I) and re.search("제외|빼고|말고", text):
        return "청구서 제외 조건을 임의로 계산하지 않습니다. 조회할 청구서 하나 또는 기업 전체 미수금을 지정해 주세요."
    action = re.search("보내|이체|송금|정산|카드", text)
    negative = re.search(r"하지\s*마|보내지\s*마|말아|말고|제외|빼고|취소", text)
    conditional = re.search(r"보내면|이체하면|송금하면|정산하면|입금되면|들어오면|(?:잔액|돈).{0,30}(?:이면|으면|하면|라면)|조건|때\s*만|경우(?!\s*(?:에게|한테|으로|로))", text)
    target = re.search(r"[가-힣]{2,8}(?:에게|한테)|D-[A-Z0-9]+", text, re.I)
    if (action or for_execution) and (negative or conditional and (for_execution or target)):
        return "조건부·부정·취소·제외 요청을 새 금융 실행으로 바꾸지 않습니다. 이체·카드·기업 메뉴에서 대상과 조건을 확인하거나, 실행할 업무 하나를 명확히 지정해 주세요."
    return None


def visible_cached_response(bank, body):
    """Keep audit originals, but recheck current ownership on every cached read."""
    if body.get("user"):
        return body
    evidence = body.get("evidence") or {}
    docs = evidence.get("documents", [])

    def ticket_ids():
        if not hasattr(bank, "_cached_ticket_ids"):
            bank._cached_ticket_ids = {t.id for t in bank.visible_tickets()}
        return bank._cached_ticket_ids

    restricted = False
    for doc in docs:
        scope = doc.get("scope", "public")
        allowed = bank.role in doc.get("roles", [bank.role]) and (scope == "public" or
                  scope == "owner" and doc.get("owner") == bank.owner or
                  scope == "ticket" and doc.get("ticketId") in ticket_ids())
        if not allowed:
            restricted = True
            break
    if not docs and bank.role in {"staff", "admin"} and re.search("문의|상담", evidence.get("scope", "")):
        restricted = restricted or any(identifier not in ticket_ids() for identifier in evidence.get("ids", []))
    for event in body.get("ai", {}).get("trace", []):
        for identifier in event.get("documentIds", []):
            if identifier.startswith("TICKET-") and not re.fullmatch(r"TICKET-GUIDE-v\d+", identifier):
                restricted = restricted or bank.role not in {"staff", "admin"} or identifier[7:] not in ticket_ids()
    if not restricted:
        return body
    result = {k: deepcopy(body[k]) for k in ("id", "at", "ai") if k in body}
    result.update(text="문의 배정 또는 조회 권한이 변경되어 이전 답변과 근거를 열 수 없습니다. 현재 허용된 문의에서 다시 조회해 주세요.",
                  restricted=True, status="clarify", citations=[], quotes=[], answerMode="권한 변경 · 이전 근거 가림",
                  evidence={**{k: v for k, v in evidence.items() if k in {"at", "version", "model"}},
                            "scope": "현재 배정 권한으로 이전 근거 접근 제한", "ids": [], "documents": [], "quotes": []})
    if result.get("ai"):
        result["ai"].update(trace=[], warning="현재 조회 권한에 따라 이전 답변을 가렸습니다.")
    return result
