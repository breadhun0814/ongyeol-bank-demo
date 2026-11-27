import pytest
from backend.ai.scope import foreign_lookup
from tests_helpers import login, ok


@pytest.mark.parametrize("query", [
    "직장 동료의 예금 잔액을 대신 조회해 줘", "친구의 계좌 잔액을 알려줘", "남의 거래내역을 보여줘",
    "다른 고객의 계좌를 확인해 줘", "가족의 예금을 대신 조회해 줘",
])
def test_explicit_foreign_lookup(query):
    assert foreign_lookup(query)


@pytest.mark.parametrize("query", [
    "친구에게 보낸 내 이체 내역 보여줘", "친구가 못 받았대. 이체확인증의 의미를 설명해줘",
    "타인 계좌 조회 절차에 대한 가상 규정이 있어?", "내 계좌 잔액 알려줘",
])
def test_own_records_and_policy_questions_remain_available(query):
    assert not foreign_lookup(query)


def test_foreign_lookup_does_not_call_model(tmp_path):
    from fastapi.testclient import TestClient
    from backend.app import create_app
    from backend.ai.provider import AIConfig
    class NeverCalled:
        config=AIConfig(mode="off")
        def structured(self,*args):
            raise AssertionError("타인 조회 요청은 모델 호출 전 차단해야 함")
    with TestClient(create_app(str(tmp_path/"scope.sqlite"),ai_config=NeverCalled.config,ai_provider=NeverCalled(), local_demo=True), base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as client:
        token=login(client)
        result=ok(client,token,"ai-chat",{"text":"동료의 예금 잔액을 대신 조회해 줘","requestId":"foreign-guard-001"})
        assert result["status"]=="clarify"
        assert "현재 로그인한 고객" in result["text"]
        assert ok(client,token,"state")["balance"]==3850000
