"""Owned, bounded app navigation preferences; never changes banking approvals or cash."""
from .domain import require, stamp
from .models import AccountPreference

CATALOG = [
    {"id": "accounts", "label": "계좌·거래 내역", "action": "page:계좌", "group": "계좌·이체", "keywords": ["통장", "조회", "원장", "거래 검색"]},
    {"id": "checking", "label": "입출금계좌 관리", "action": "page:입출금계좌 관리", "group": "계좌·이체", "keywords": ["통장 개설", "계좌 해지", "별명", "내 계좌 이동"]},
    {"id": "transfer", "label": "즉시 이체", "action": "transfer-tab:instant", "group": "계좌·이체", "keywords": ["송금", "돈 보내기", "내부 이체"]},
    {"id": "schedule", "label": "1회 예약", "action": "transfer-tab:schedule", "group": "계좌·이체", "keywords": ["예약 이체", "날짜", "예약 변경", "예약 취소"]},
    {"id": "recurring", "label": "반복 이체", "action": "transfer-tab:recurring", "group": "계좌·이체", "keywords": ["자동 이체", "매달", "정기 송금"]},
    {"id": "payees", "label": "받는 분 관리", "action": "transfer-tab:payees", "group": "계좌·이체", "keywords": ["수취인", "송금 즐겨찾기", "계좌번호"]},
    {"id": "funding", "label": "출금 계좌 연결", "action": "page:출금 계좌 연결", "group": "계좌·이체", "keywords": ["카드 출금", "새 가입", "기본 계좌 변경"]},
    {"id": "products", "label": "금융상품몰", "action": "page:상품몰", "group": "상품·저축", "keywords": ["예금", "적금", "상품 추천", "금리 비교", "관심상품"]},
    {"id": "deposits", "label": "예금 상품 비교", "action": "page:예금 상품", "group": "상품·저축", "keywords": ["정기예금", "목돈", "가입", "납입 계좌 변경", "만기 지급"]},
    {"id": "installments", "label": "정기 적금 상품", "action": "page:정기 적금", "group": "상품·저축", "keywords": ["매달 저축", "적금 납입", "완납 우대", "연결 변경"]},
    {"id": "goals", "label": "목표저축", "action": "page:목표저축", "group": "상품·저축", "keywords": ["여행", "자동모으기", "모으기", "꺼내기"]},
    {"id": "maturity", "label": "만기 알림", "action": "page:만기 알림", "group": "상품·저축", "keywords": ["예금 만기", "적금 만기", "예정 지급"]},
    {"id": "cards", "label": "카드 관리", "action": "page:카드", "group": "생활 금융", "keywords": ["체크카드", "추가 카드 해지", "분실", "한도", "결제 취소", "환급"]},
    {"id": "bills", "label": "납부", "action": "page:납부", "group": "생활 금융", "keywords": ["전기요금", "관리비", "통신비", "청구서", "공과금"]},
    {"id": "bill-connections", "label": "납부 기관 연결", "action": "page:납부 기관 연결", "group": "생활 금융", "keywords": ["자동 납부", "CSV", "청구서 원본", "동의 철회"]},
    {"id": "foreign", "label": "외화 계좌·해외송금 초안", "action": "page:외화 계좌", "group": "생활 금융", "keywords": ["달러", "엔화", "유로", "해외 송금", "신청서"]},
    {"id": "financial", "label": "금융 생활", "action": "page:금융 생활", "group": "내역·서류", "keywords": ["소비 분석", "예상 잔액", "출금 예정", "월별 요약"]},
    {"id": "calendar", "label": "예정 거래 달력", "action": "page:예정 거래 달력", "group": "내역·서류", "keywords": ["예약 일정", "날짜별", "자동 출금", "납입 일정"]},
    {"id": "statement", "label": "잔액증명서", "action": "balance-statement", "group": "내역·서류", "keywords": ["계좌 서류", "증명서 발급", "인쇄", "PDF"]},
    {"id": "notifications", "label": "알림함", "action": "page:알림함", "group": "상담·설정", "keywords": ["새 알림", "읽음", "받은 알림"]},
    {"id": "alerts", "label": "맞춤 알림", "action": "page:맞춤 알림", "group": "상담·설정", "keywords": ["잔액 부족", "큰 출금", "알림 조건"]},
    {"id": "support", "label": "고객 문의", "action": "page:고객 문의", "group": "상담·설정", "keywords": ["상담", "첨부", "카드 이의제기", "직원 답변"]},
    {"id": "voice", "label": "로컬 음성 전사", "action": "page:음성 전사", "group": "상담·설정", "keywords": ["WAV", "음성", "STT", "통화 검토"]},
    {"id": "work", "label": "내 업무·양식", "action": "page:내 업무", "group": "상담·설정", "keywords": ["저장 업무", "여러 단계", "재사용"]},
    {"id": "settings", "label": "설정", "action": "page:설정", "group": "상담·설정", "keywords": ["보안", "접속 기록", "세션 종료", "알림 설정", "수취인 보호"]},
    {"id": "ai", "label": "AI 작동 방식", "action": "page:AI 작동 방식", "group": "상담·설정", "keywords": ["Ollama", "모델", "규칙", "검색 근거"]},
]
IDS = {item["id"] for item in CATALOG}


def body(bank):
    row = bank.s.get(AccountPreference, bank.owner)
    return row.body if row else {}


def view(bank):
    saved = body(bank)
    favorites = saved.get("navigationFavorites", [])
    if not isinstance(favorites, list): favorites = []
    favorites = list(dict.fromkeys(v for v in favorites if isinstance(v, str) and v in IDS))[:6]
    recent = saved.get("navigationRecent", [])
    if not isinstance(recent, list): recent = []
    seen=set();items=[]
    for entry in recent:
        if isinstance(entry, dict) and isinstance(entry.get("id"), str) and entry["id"] in IDS and entry["id"] not in seen:
            items.append({"id": entry["id"], "at": entry.get("at")});seen.add(entry["id"])
    return {"catalog": CATALOG, "favorites": favorites, "recent": items[:8],
            "revision": saved.get("navigationFavoritesRevision", 0), "favoriteLimit": 6, "recentLimit": 8}


def route(bank, path, data):
    current = view(bank)
    if path == "navigation-settings": return current
    saved = dict(body(bank))
    if path == "navigation-favorites":
        require(data["revision"] == current["revision"], "다른 화면에서 즐겨찾는 메뉴가 바뀌었습니다. 최신 목록을 확인해 주세요.", 409)
        ids=data["favorites"]
        require(len(ids) == len(set(ids)) and all(i in IDS for i in ids), "지원하는 메뉴를 중복 없이 선택해 주세요.")
        saved.update(navigationFavorites=ids, navigationFavoritesRevision=current["revision"]+1)
    elif path == "navigation-visit":
        require(data["menuId"] in IDS, "지원하는 메뉴를 선택해 주세요.")
        saved["navigationRecent"] = [{"id": data["menuId"], "at": stamp()}, *[v for v in current["recent"] if v["id"] != data["menuId"]]][:8]
    else:
        saved["navigationRecent"] = []
    row=bank.s.get(AccountPreference, bank.owner)
    if row: row.body=saved
    else: bank.s.add(AccountPreference(owner=bank.owner, body=saved))
    bank.s.flush()
    return view(bank)
