"""Fictional debit-card programmes with immediate discounts, not future cashback promises."""
import json
import re
from typing import Literal
from pydantic import Field, StrictInt

from .domain import require, won
from .models import CardPayment
from .recurring import clock_date
from .schemas import Input

CATEGORIES={'food':'식비','transport':'교통','shopping':'쇼핑','living':'생활','other':'기타'}
PRODUCTS=[
 {'id':'CHECK-BASIC','version':1,'name':'온결 기본 체크','annualFee':0,'rateBps':0,'monthlyCap':0,'minimumPayment':1,'categories':[],'summary':'별도 할인 조건 없이 가상 결제와 카드 관리에 집중하는 기본 체크카드'},
 {'id':'CHECK-DAILY','version':1,'name':'온결 데일리 체크','annualFee':0,'rateBps':200,'monthlyCap':10000,'minimumPayment':1000,'categories':['food','living'],'summary':'식비와 생활 결제 2% 즉시 할인, 월 최대 1만 원'},
 {'id':'CHECK-MOVE','version':1,'name':'온결 무브 체크','annualFee':0,'rateBps':500,'monthlyCap':5000,'minimumPayment':1000,'categories':['transport'],'summary':'교통 결제 5% 즉시 할인, 월 최대 5천 원'},
 {'id':'CHECK-SHOP','version':1,'name':'온결 쇼핑 체크','annualFee':0,'rateBps':150,'monthlyCap':10000,'minimumPayment':1000,'categories':['shopping'],'summary':'쇼핑 결제 1.5% 즉시 할인, 월 최대 1만 원'},
]
NOTICE='가상 체크카드 상품입니다. 신용·실물 카드 발급이나 외부 결제는 하지 않습니다. 할인은 승인 시 즉시 반영하며 취소 시 실제 출금액만 돌려줍니다.'


def find(identifier,bank=None):
    if bank is not None:
        from .product_revisions import resolve
        return resolve(bank,'card',identifier)
    return next((p for p in PRODUCTS if p['id']==identifier),None)


def view(p):
    return {**p,'availableForNew':p.get('availableForNew',True),'effectiveDate':p.get('effectiveDate'),'documentId':p['id']+'-v'+str(p['version']), 'terms':[
      '개인 시연 계정에서 이용할 수 있는 가상 체크카드입니다. 연회비 0원, 전월 실적 조건 없음.',
      p['summary']+'. 건별 최소 '+won(p['minimumPayment'])+' 이상에만 적용합니다.',
      '원 미만 버림. 모의 달 기준 고객·상품별 할인 한도를 사용하며 같은 상품으로 돌아와도 사용 한도는 초기화하지 않습니다.',
      '가맹점 분류는 시연 입력값입니다. 과거 거래의 분류를 나중에 고쳐도 당시 할인은 다시 계산하지 않습니다.',
      '다른 상품으로 변경해도 과거 거래의 상품·할인·실제 출금액을 보존합니다. 취소하면 원래 거래 달의 할인 사용분을 되돌립니다.',
      NOTICE]}


def current(bank,owner=None):
    from .cards import profile
    return profile(bank,owner).body.get('productContract',PRODUCTS[0])


def used(bank,product_id,month,owner=None):
    return sum(p.body.get('discountAmount',0) for p in bank.rows(CardPayment,owner) if p.body['status']=='승인 완료' and p.body.get('benefitContract',{}).get('id')==product_id and p.body.get('mockDate','')[:7]==month)


def summary(bank,owner=None):
    product=current(bank,owner)
    month=clock_date(bank).isoformat()[:7]
    active=[p for p in bank.rows(CardPayment,owner) if p.body['status']=='승인 완료' and p.body.get('mockDate','')[:7]==month]
    spent=used(bank,product['id'],month,owner)
    return {'product':view(product),'month':month,'productDiscountUsed':spent,'productDiscountRemaining':max(0,product['monthlyCap']-spent),
            'totalDiscount':sum(p.body.get('discountAmount',0) for p in active),'grossPayments':sum(p.amount for p in active),
            'actualDebits':sum(p.body.get('netAmount',p.amount) for p in active)}


def quote(bank,amount,category,product=None):
    product=product or current(bank)
    month=clock_date(bank).isoformat()[:7]
    remaining=max(0,product['monthlyCap']-used(bank,product['id'],month))
    eligible=category in product['categories'] and amount>=product['minimumPayment']
    discount=min(remaining,amount*product['rateBps']//10000) if eligible else 0
    reason='대상 업종·최소 결제금액·월 한도 적용' if discount else '이 상품의 할인 없음' if not product['rateBps'] else '최소 결제금액 미달' if amount<product['minimumPayment'] else '대상 업종 아님' if category not in product['categories'] else '월 할인 한도 소진'
    return {'grossAmount':amount,'discountAmount':discount,'netAmount':amount-discount,'benefitContract':dict(product),
            'benefitMonth':month,'benefitRemainingAfter':remaining-discount,'benefitReason':reason}


def route(bank,path,data):
    from .product_revisions import catalogue
    if path=='card-products':return {'products':[view(p) for p in catalogue(bank,'card')],'benefits':summary(bank),'notice':NOTICE}
    product=find(data['productId'],bank) if data.get('productId') else current(bank)
    require(product,'가상 카드 상품을 찾을 수 없습니다.',404)
    if path=='card-benefit-quote':return {**quote(bank,data['amount'],data['category'],product),'product':view(product),'category':data['category'],'simulation':True}
    require(product.get('availableForNew',True),'신규 적용을 중지한 가상 카드 상품입니다.',409)
    from .cards import profile
    card=profile(bank)
    require(not card.body['lost'],'분실 신고 중인 카드는 상품을 변경할 수 없습니다.',409)
    require((product['id'],product['version'])!=(current(bank)['id'],current(bank)['version']),'현재 이용 중인 카드 상품 조건입니다.',409)
    return bank.preview(path,{'owner':bank.owner,'cardRevision':card.revision,'accountVersion':bank.account().version,
                             'previousProduct':dict(current(bank)),'productContract':dict(product),'notice':NOTICE})


def confirm(bank,data,*,issue=False):
    from .cards import profile,audit,demo_number
    card=profile(bank)
    require(data['owner']==bank.owner,'이 고객의 카드 상품을 변경할 수 없습니다.',403)
    require(card.revision==data['cardRevision'] and bank.account().version==data['accountVersion'],'카드나 계좌 상태가 바뀌었습니다. 다시 확인해 주세요.',409)
    require(not card.body['lost'] and find(data['productContract']['id'],bank)==data['productContract'],'카드 상태나 상품 조건이 바뀌었습니다.',409)
    previous=dict(current(bank))
    card.body={**card.body,'productContract':dict(data['productContract'])}
    if issue:
        card.body={**card.body,'reissues':card.body.get('reissues',0)+1,'replacement':'발급 완료'}
    card.revision+=1
    bank.account().version+=1
    audit(bank,bank.owner,'가상 체크카드 발급' if issue else '가상 카드 상품 변경',previous,productId=data['productContract']['id'])
    bank.notify(bank.owner,data['productContract']['name']+' 가상 상품 적용 · 과거 거래 조건은 유지')
    result={'product':view(data['productContract']),'previousProduct':view(previous)}
    if issue:
        result['demoCardNumber']=demo_number(card)
    return result


class CardProductIntent(Input):
    action:Literal['browse','detail','benefit','change']='browse'
    productIds:list[str]=Field(default_factory=list,max_length=4)
    amount:StrictInt|None=Field(default=None,ge=1,le=100000000)
    category:Literal['food','transport','shopping','living','other']|None=None


def chat(bank,text,provider=None):
    if bank.role!='personal':return None
    from .product_revisions import catalogue
    available=catalogue(bank,'card')
    last=next((m for m in reversed(bank.history()) if not m.get('user')),{}).get('cardProductContext',{})
    ids=[p['id'] for p in available if p['name'] in text or p['id'] in text]
    follow=bool(last and re.search(r'그\s*카드|이\s*카드|첫\s*번째|두\s*번째|세\s*번째|네\s*번째|그중',text))
    own_benefits=bool(re.search(r'내\s*카드|현재\s*카드',text) and re.search(r'혜택|할인|식비|교통|쇼핑|생활',text))
    if not (ids or follow or own_benefits or re.search(r'카드\s*(?:상품|혜택|추천|할인)|체크카드\s*추천|이번\s*달.*(?:카드|할인)',text)):return None
    if not ids and follow:
        ordinal=re.search(r'(첫|두|세|네)\s*번째',text)
        index={'첫':0,'두':1,'세':2,'네':3}.get(ordinal[1]) if ordinal else None
        ids=last.get('productIds',[])[:]
        if index is not None:ids=ids[index:index+1]
    category=next((key for key,label in CATEGORIES.items() if label in text),None)
    from .ai.workflow import money_in_text,invalid_money_literal
    amounts=money_in_text(text)
    amount=amounts[0] if len(amounts)==1 and not invalid_money_literal(text,amounts) and amounts[0]<=100000000 else None
    mode,raw='rules',None
    if provider:
        from .ai.provider import LocalAIError
        try:
            extraction=provider.structured(CardProductIntent,'가상 체크카드 상품 요청을 구조화한다. catalog의 ID만 선택한다. 질문·비교를 change로 실행하지 않는다. 없는 금액을 만들지 않는다.',json.dumps({'text':text,'catalog':available,'prior':last},ensure_ascii=False))
            raw=extraction.model_dump();mode='local'
        except LocalAIError:pass
    changing=bool(re.search(r'바꿔|변경해|적용해|신청해',text))
    if changing:
        if len(ids)!=1 or re.search(r'하지\s*마|말고|취소|경우|하면|이면|으면|라면|승인\s*없이|자동으로|대신',text):
            return {'text':'변경할 가상 체크카드 상품 하나를 지정해 주세요. 조건부·부정 요청은 변경하지 않습니다.','cardMode':mode,'cardExtraction':raw}
        if not find(ids[0],bank).get('availableForNew',True):
            return {'text':'현재 신규 적용을 중지한 카드 상품입니다. 기존 적용 조건과 과거 거래는 유지합니다.','cardMode':mode,'cardExtraction':raw}
        return {'_cardProductRequest':{'productId':ids[0]},'text':'카드 상품 변경 내용을 확인해 주세요.','cardMode':mode,'cardExtraction':raw}
    own_request=bool(re.search(r'내\s*카드|현재\s*(?:카드|이용)|이번\s*달',text)) and '추천' not in text
    raw_products=[current(bank)] if own_request else [find(i,bank) for i in ids if find(i,bank)]
    if not raw_products:raw_products=[p for p in available if p.get('availableForNew',True) and (not category or category in p['categories'])]
    products=[view(p) for p in raw_products]
    lines=[p['name']+' · '+p['summary']+' · 연회비 0원' for p in products]
    lines.extend(p['name']+' · '+('현재 적용 조건' if own_request else '신규 조건')+' v'+str(p['version'])+(' · 신규 적용 중지' if not p['availableForNew'] else '') for p in products)
    quotes=[]
    if amount and category:
        for p,raw_product in zip(products,raw_products):
            q=quote(bank,amount,category,raw_product);quotes.append(q)
            lines.append(p['name']+' · 결제 '+won(amount)+' · 할인 '+won(q['discountAmount'])+' · 실제 출금 '+won(q['netAmount']))
    own=summary(bank)
    lines.append('현재 이용 상품 '+own['product']['name']+' · '+own['month']+'월 취소 제외 할인 합계 '+won(own['totalDiscount'])+' · 현재 상품 남은 할인 한도 '+won(own['productDiscountRemaining']))
    if len(products)==1:lines.extend(products[0]['terms'][1:5])
    return {'text':'\n'.join(lines)+'\n'+NOTICE,'cardProducts':products,'cardBenefitQuotes':quotes,
            'cardProductContext':{'productIds':[p['id'] for p in products]},'cardMode':mode,'cardExtraction':raw,
            'evidence':bank.evidence([p['documentId'] for p in products],'가상 카드 상품 원본·고객별 모의 월 할인 사용·서버 정수 계산')}
