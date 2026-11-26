"""Exact source-account instructions; never drop an unsupported account qualifier."""
import re


def chat(bank,text):
    from .everyday_chat import account_id,amount,request
    from .funding_accounts import SERVICES,source_id,settings
    change=re.fullmatch(r'(카드|예적금|예약 이체|반복 이체)\s*출금\s*계좌(?:를)?\s+(.+?)(?:으로|로)\s*(?:연결|변경)해\s*줘',text)
    if change:
        service={'카드':'card','예적금':'savings','예약 이체':'schedule','반복 이체':'recurring'}[change[1]]
        source=account_id(bank,change[2].strip())
        if source==source_id(bank,service):return {'text':'이미 해당 출금 계좌에 연결되어 있습니다. 기존 계약과 과거 거래는 변경하지 않습니다.','everydayPage':'출금 계좌 연결'}
        if source:
            return request('funding-change-preview',{'service':service,'accountId':source,'revision':settings(bank)['revision'],'reason':'채팅에서 명시한 '+change[1]+' 출금 계좌 연결'},'현재와 새 연결 계좌, 적용 범위를 확인해 주세요. 연결만으로 출금하지 않습니다.','출금 계좌 연결')
    if re.fullmatch(r'(?:내\s*)?출금\s*계좌\s*연결\s*(?:목록|현황)(?:\s*(?:알려\s*줘|보여\s*줘))?',text):
        data=settings(bank)
        return {'text':'\n'.join(row['label']+' · '+row['account']['name'] for row in data['services'])+'\n'+data['notice'],'everydayPage':'출금 계좌 연결'}
    if change or re.search(r'출금\s*계좌.*(?:연결|변경)',text):
        return {'text':'서비스와 내 계좌의 정확한 이름을 지정해 주세요. 예: 카드 출금 계좌를 생활비 통장으로 연결해줘. 기존 계약을 한꺼번에 옮기지는 않습니다.','everydayPage':'출금 계좌 연결'}
    recipient=r'([가-힣]{2,8})(?:에게|한테)'
    prefix=r'(.+?)에서\s+'+recipient+r'\s+'
    money=r'((?:[1-9]\d*|[1-9]\d{0,2}(?:,\d{3})+)\s*(?:만|천)?\s*원)'
    opening=re.fullmatch(r'(.+?)에서\s+(.+?)\s+(?:매달\s+|매월\s+)?'+money+r'\s*가입(?:신청)?해\s*줘',text)
    if opening:
        from .savings import PRODUCTS,INSTALLMENT_PRODUCTS
        found=[p for p in [*PRODUCTS,*INSTALLMENT_PRODUCTS] if opening[2].strip() in {p['id'],p['name']}]
        source=account_id(bank,opening[1].strip());value=amount(opening[3])
        if source and value and len(found)==1:
            return request('savings-open-preview',{'productId':found[0]['id'],'amount':value,'sourceAccountId':source},'가입할 상품과 출금·납입·만기 지급 계좌를 확인해 주세요. 확인 전에는 출금하지 않습니다.','상품몰')
    recurring=re.fullmatch(prefix+r'(매일|매주|매달)\s+(.+?)\s+([1-9]\d?)회\s+(\d{4}-\d{2}-\d{2})부터\s+(?:반복\s*이체|자동\s*이체)\s*(?:등록)?해\s*줘',text)
    scheduled=re.fullmatch(prefix+r'(.+?)\s+([1-9]\d{0,2})일\s*후\s*예약(?:\s*이체)?해\s*줘',text)
    instant=None if recurring or scheduled else re.fullmatch(prefix+money+r'\s*(?:보내\s*줘|송금해\s*줘|이체해\s*줘)',text)
    match=recurring or scheduled or instant
    if match:
        source=account_id(bank,match[1].strip())
        value=amount(match[4] if recurring else match[3])
        if source and value:
            data={'recipient':match[2],'amount':value,'sourceAccountId':source}
            if recurring and int(match[5])<=60:
                data.update(unit={'매일':'day','매주':'week','매달':'month'}[match[3]],interval=1,remainingRuns=int(match[5]),firstDate=match[6])
                return request('recurring-preview',data,'출금 계좌와 첫 실행일·반복 횟수를 확인해 주세요. 등록만으로 출금하지 않습니다.','이체')
            if scheduled and int(match[4])<=365:
                data['days']=int(match[4])
                return request('schedule-preview',data,'예약할 출금 계좌와 날짜를 확인해 주세요. 등록만으로 출금하지 않습니다.','이체')
            if instant:
                return request('transfer-preview',data,'보내는 계좌와 받는 분·금액을 확인해 주세요. 확인 전에는 출금하지 않습니다.','이체')
    if match or opening or re.search(r'에서.+(?:보내|이체|송금|가입해|가입신청|납입해|결제해)',text):
        return {'text':'출금 계좌의 정확한 이름과 금액·일정을 한 가지씩 지정해 주세요. 예: 생활비 통장에서 김하늘에게 1만 원 보내줘 / 생활비 통장에서 김하늘에게 1만 원 3일 후 예약 이체해줘. 반복 이체는 “생활비 통장에서 김하늘에게 매달 1만 원 3회 YYYY-MM-DD부터 반복 이체 등록해줘”처럼 첫 날짜를 지정하거나 이체 화면에서 선택하세요. 계좌 조건을 생략해 대신 실행하지 않습니다.','everydayPage':'이체'}
    return None
