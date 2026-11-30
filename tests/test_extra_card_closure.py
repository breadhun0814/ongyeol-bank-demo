"""A card can close without deleting charges or changing their refund destination."""
import pytest
from fastapi.testclient import TestClient

from backend.app import create_app
from backend.db import transaction
from backend.models import CardProfile
from test_api import bank, login, ok, post
from test_next_banking import chat, approve
from test_retail_services import confirm


def opened(client, token, name="교통카드", account="DEMO-CHECKING"):
    return confirm(client, token, "extra-card-open", {"name":name,"accountId":account,"limit":1000})


def card(client, token, identifier):
    return next(c for c in ok(client, token, "state")["card"]["extraCards"] if c["id"]==identifier)


def close(client, token, c):
    return confirm(client, token, "extra-card-close", {"id":c["id"],"reason":"사용하지 않는 추가 카드 정리"})


def test_close_requires_approval_keeps_history_and_does_not_touch_cash(bank):
    t=login(bank);c=opened(bank,t);before=ok(bank,t,"state")
    p=ok(bank,t,"extra-card-close-preview",{"id":c["id"],"reason":"정리"})
    assert card(bank,t,c["id"])["status"]=="사용 중"
    done=ok(bank,t,"extra-card-close-confirm",{"id":p["id"]})
    assert ok(bank,t,"extra-card-close-confirm",{"id":p["id"]})==done
    state=ok(bank,t,"state");assert state["balance"]==before["balance"]
    assert card(bank,t,c["id"])["number"]==c["number"] and done["status"]=="해지 완료"
    history=[e for e in state["card"]["history"] if e.get("extraCardId")==c["id"]]
    assert len(history)==1 and history[0]["reason"]=="정리"
    assert history[0]["before"]["extraCards"][0]["status"]=="사용 중"
    assert history[0]["after"]["extraCards"][0]["status"]=="해지 완료"


def test_closed_card_slot_can_be_reused_without_deleting_old_card(bank):
    t=login(bank);cards=[opened(bank,t,f"합성 카드{i}") for i in range(4)]
    assert post(bank,t,"extra-card-open-preview",{"name":"다섯 카드","accountId":"DEMO-CHECKING","limit":1000}).status_code==409
    close(bank,t,cards[0]);new=opened(bank,t,"다섯 카드")
    assert new["id"]!=cards[0]["id"]
    state=ok(bank,t,"state")["card"]["extraCards"]
    assert len(state)==5 and sum(c["status"]=="사용 중" for c in state)==4


def test_closed_card_rejects_new_payments_updates_and_second_close(bank):
    t=login(bank);c=opened(bank,t)
    payment=ok(bank,t,"extra-card-pay-preview",{"id":c["id"],"merchant":"합성 매장","amount":100})
    close(bank,t,c)
    assert post(bank,t,"extra-card-pay-confirm",{"id":payment["id"]}).status_code==409
    for op,data in [("extra-card-pay-preview",{"id":c["id"],"merchant":"합성 매장","amount":100}),
                    ("extra-card-update-preview",{**{k:c[k] for k in ("id","name","accountId","limit")},"locked":False}),
                    ("extra-card-close-preview",{"id":c["id"],"reason":"재요청"})]:
        assert post(bank,t,op,data).status_code==409
    assert ok(bank,t,"state")["balance"]==3850000


def test_foreign_customer_and_staff_cannot_close_card(bank):
    t=login(bank);c=opened(bank,t)
    assert post(bank,login(bank,username="personal-2"),"extra-card-close-preview",{"id":c["id"],"reason":"침범"}).status_code==404
    assert post(bank,login(bank,"staff"),"extra-card-close-preview",{"id":c["id"],"reason":"침범"}).status_code==403


def test_changed_card_invalidates_old_close_approval(bank):
    t=login(bank);c=opened(bank,t);p=ok(bank,t,"extra-card-close-preview",{"id":c["id"],"reason":"정리"})
    confirm(bank,t,"extra-card-update",{**{k:c[k] for k in ("id","name","accountId","limit")},"locked":True})
    assert post(bank,t,"extra-card-close-confirm",{"id":p["id"]}).status_code==409
    assert card(bank,t,c["id"])["status"]=="사용 중"


def test_old_statusless_card_remains_usable_and_closable(bank):
    t=login(bank);c=opened(bank,t)
    with transaction(bank.app.state.engine) as s:
        profile=next(p for p in s.query(CardProfile).all() if any(v["id"]==c["id"] for v in p.body.get("extraCards",[])))
        profile.body={**profile.body,"extraCards":[{k:v for k,v in item.items() if k!="status"} for item in profile.body["extraCards"]]}
    confirm(bank,t,"extra-card-pay",{"id":c["id"],"merchant":"이전 카드 결제","amount":100})
    assert close(bank,t,c)["status"]=="해지 완료"


def test_close_keeps_original_refund_account_after_funding_changes(bank):
    t=login(bank);old=confirm(bank,t,"checking-open",{"name":"원 결제 통장"});new=confirm(bank,t,"checking-open",{"name":"새 연결 통장"})
    confirm(bank,t,"own-move",{"fromAccountId":"DEMO-CHECKING","toAccountId":old["id"],"amount":1000})
    c=opened(bank,t,account=old["id"]);payment=confirm(bank,t,"extra-card-pay",{"id":c["id"],"merchant":"합성 매장","amount":250})
    confirm(bank,t,"extra-card-update",{**{k:c[k] for k in ("id","name","limit")},"accountId":new["id"],"locked":False})
    before=ok(bank,t,"state")["balance"];close(bank,t,c);assert ok(bank,t,"state")["balance"]==before
    groups=lambda i:{g["code"] for g in ok(bank,t,"checking-detail",{"id":i})["connections"]["groups"]}
    assert "extra-cards" not in groups(new["id"]) and "card-refunds" in groups(old["id"])
    confirm(bank,t,"checking-close",{"id":new["id"]})
    confirm(bank,t,"card-cancel",{"id":payment["id"]})
    assert ok(bank,t,"checking-detail",{"id":old["id"]})["account"]["balance"]==1000
    assert card(bank,t,c["id"])["status"]=="해지 완료"


def test_staff_dispute_refund_after_card_closure_restores_original_debit(bank):
    t=login(bank);staff=login(bank,"staff");c=opened(bank,t)
    payment=confirm(bank,t,"extra-card-pay",{"id":c["id"],"merchant":"합성 매장","amount":250})
    ticket=confirm(bank,t,"card-dispute",{"id":payment["id"],"reason":"결제 확인"})
    ok(bank,staff,"reply",{"id":ticket["id"],"reply":"검토 완료","disputeOutcome":"결제 이상 의심"})
    close(bank,t,c);confirm(bank,staff,"dispute-refund",{"id":ticket["id"]})
    assert ok(bank,t,"state")["balance"]==3850000 and card(bank,t,c["id"])["status"]=="해지 완료"


@pytest.mark.parametrize("reason",["", "   ", None])
def test_close_requires_nonempty_reason(bank,reason):
    t=login(bank);c=opened(bank,t)
    assert post(bank,t,"extra-card-close-preview",{"id":c["id"],"reason":reason}).status_code==422
    assert card(bank,t,c["id"])["status"]=="사용 중"


@pytest.mark.parametrize("text",["교통카드 해지하지마","잔액이 있으면 교통카드 해지해줘","교통카드랑 생활카드 해지해줘"])
def test_negated_conditional_or_multiple_cards_never_close(bank,text):
    t=login(bank);c=opened(bank,t);opened(bank,t,"생활카드");response=chat(bank,t,text)
    assert not response.get("operation") and card(bank,t,c["id"])["status"]=="사용 중"


def test_chat_cancel_then_restart_and_confirm_keeps_exactly_one_closure(tmp_path,monkeypatch):
    monkeypatch.setenv("BANK_AI_MODE","off");database=str(tmp_path/"restart.sqlite")
    def client():return TestClient(create_app(database,local_demo=True),base_url="http://127.0.0.1",client=("127.0.0.1",50000))
    with client() as first:
        t=login(first);c=opened(first,t);cancelled=chat(first,t,"교통카드 해지해줘")
        assert cancelled["ai"]["mode"]=="rules" and cancelled["operation"]=="extra-card-close-confirm"
        ok(first,t,"ai-resume",{"workflowId":cancelled["id"],"approved":False})
        assert card(first,t,c["id"])["status"]=="사용 중"
        pending=chat(first,t,'“교통카드” 해지해줘');assert pending["status"]=="awaiting"
    with client() as second:
        done=approve(second,t,pending);assert "해지했습니다" in done["text"]
        assert approve(second,t,pending)==done
        assert card(second,t,c["id"])["status"]=="해지 완료"
        assert ok(second,t,"state")["balance"]==3850000
