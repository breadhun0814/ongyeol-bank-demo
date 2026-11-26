"""Approved, dated public catalogue revisions; existing contracts are snapshots."""
from datetime import date, timedelta

from .domain import require, stamp, uid, won
from .models import Meta
from .recurring import clock_date

KEY = 'product-catalog-revisions'
NOTICE = '가상 상품의 신규 가입 조건만 개정합니다. 기존 예적금 계약·카드 적용 조건·과거 거래는 자동으로 바꾸지 않습니다. 적용일은 은행 모의 날짜 기준입니다.'


def store(bank):
    row = bank.s.get(Meta, KEY)
    return row.body if row else {'revision':0, 'items':[], 'cancellations':[]}


def bases(family):
    if family == 'savings':
        from .savings import PRODUCTS, INSTALLMENT_PRODUCTS
        return [*PRODUCTS, *INSTALLMENT_PRODUCTS]
    from .card_products import PRODUCTS
    return PRODUCTS


def base(family, identifier):
    return next((dict(p) for p in bases(family) if p['id']==identifier), None)


def alive(data, family, identifier):
    canceled = {c['revisionId'] for c in data['cancellations']}
    return [r for r in data['items'] if r['family']==family and r['productId']==identifier and r['id'] not in canceled]


def resolve(bank, family, identifier, data=None):
    original = base(family,identifier)
    if not original: return None
    today = clock_date(bank).isoformat()
    effective = [r for r in alive(data if data is not None else store(bank),family,identifier) if r['effectiveDate']<=today]
    return dict(max(effective,key=lambda r:(r['effectiveDate'],r['version']))['contract']) if effective else original


def catalogue(bank,family):
    data=store(bank)
    return [resolve(bank,family,p['id'],data) for p in bases(family)]


def latest(data,family,identifier):
    living=alive(data,family,identifier)
    return dict(max(living,key=lambda r:r['version'])['contract']) if living else base(family,identifier)


def details(bank,family,identifier):
    require(base(family,identifier),'가상 상품을 찾을 수 없습니다.',404)
    data=store(bank)
    canceled={c['revisionId']:c for c in data['cancellations']}
    rows=[{**r, 'status':'예약 취소' if r['id'] in canceled else '적용 예정' if r['effectiveDate']>clock_date(bank).isoformat() else '적용일 도달',
           'cancellation':canceled.get(r['id'])} for r in data['items'] if r['family']==family and r['productId']==identifier]
    current=resolve(bank,family,identifier)
    for row in rows:
        if row['status']!='예약 취소' and row['version']==current['version']:row['status']='현재 신규 조건'
    return {'family':family,'productId':identifier,'current':current,'latest':latest(data,family,identifier),
            'history':list(reversed(rows)), 'registryRevision':data['revision'],'clockDate':clock_date(bank).isoformat(),'notice':NOTICE}


def listing(bank):
    data=store(bank)
    rows=[]
    for family in ['savings','card']:
        for product in bases(family):
            current=resolve(bank,family,product['id'])
            planned=[r for r in alive(data,family,product['id']) if r['effectiveDate']>clock_date(bank).isoformat()]
            rows.append({'family':family,'productId':product['id'],'current':current,'latest':latest(data,family,product['id']), 'scheduledCount':len(planned)})
    return {'products':rows,'registryRevision':data['revision'],'clockDate':clock_date(bank).isoformat(),'notice':NOTICE}


def normalized(family,product):
    keys=['annualBps','earlyBps','minimum','maximum','completionBonusBps'] if family=='savings' else ['rateBps','monthlyCap','minimumPayment','categories']
    result={k:product.get(k,0) for k in keys}
    if family=='card':result['categories']=sorted(result['categories'])
    return {**result,'availableForNew':product.get('availableForNew',True)}


def proposal(bank,data):
    family,identifier=data['family'],data['productId']
    original=base(family,identifier)
    require(original,'가상 상품을 찾을 수 없습니다.',404)
    snapshot=store(bank)
    require(data['registryRevision']==snapshot['revision'],'상품 관리 이력이 바뀌었습니다. 다시 불러와 주세요.',409)
    try: effective=date.fromisoformat(data['effectiveDate'])
    except ValueError: require(False,'실제 존재하는 적용일을 입력해 주세요.')
    require(0<=(effective-clock_date(bank)).days<=365,'적용일은 모의 오늘부터 365일 이내로 지정해 주세요.')
    previous=latest(snapshot,family,identifier)
    require(data['effectiveDate']>=previous.get('effectiveDate',clock_date(bank).isoformat()),'더 늦은 적용 예정 조건이 있습니다. 먼저 예약을 취소하거나 그 이후 날짜를 선택해 주세요.',409)
    terms=data['savings'] if family=='savings' else data['card']
    require(terms is not None and (data['card'] is None if family=='savings' else data['savings'] is None),'선택한 상품 종류의 조건만 입력해 주세요.')
    if family=='savings':
        require(terms['minimum']<=terms['maximum'],'최소 가입액은 최대 가입액 이하여야 합니다.')
        require(terms['earlyBps']<=terms['annualBps'],'중도 해지 금리는 기본 금리 이하여야 합니다.')
        require(terms['annualBps']+terms['completionBonusBps']<=2000,'기본 금리와 우대 금리 합계는 가상 연 20% 이내입니다.')
        require(original.get('kind')=='installment' or terms['completionBonusBps']==0,'완납 우대는 적금에만 설정할 수 있습니다.')
    else:
        require(len(set(terms['categories']))==len(terms['categories']),'대상 업종을 중복 지정할 수 없습니다.')
        require((terms['monthlyCap']>0 and bool(terms['categories'])) if terms['rateBps'] else terms['monthlyCap']==0 and not terms['categories'],'할인율이 있으면 월 한도와 대상 업종이 필요하고, 할인율이 0이면 한도와 업종을 비워 주세요.')
    require(normalized(family,{**previous,**terms,'availableForNew':data['availableForNew']})!=normalized(family,previous),'변경할 상품 조건이 없습니다.')
    existing=[r for r in snapshot['items'] if r['family']==family and r['productId']==identifier]
    require(len(existing)<50 and len(snapshot['items'])<400,'가상 개정 보관 한도에 도달했습니다.',409)
    version=max([1,*[r['version'] for r in existing]])+1
    contract={**original,**terms,'version':version,'effectiveDate':data['effectiveDate'],'availableForNew':data['availableForNew']}
    if family=='card':
        from .card_products import CATEGORIES
        contract['categories']=sorted(contract['categories'])
        contract['summary']=('·'.join(CATEGORIES[c] for c in contract['categories'])+' '+f"{contract['rateBps']/100:.2f}% 즉시 할인, 월 최대 "+won(contract['monthlyCap'])) if contract['rateBps'] else '별도 할인 없이 가상 결제와 카드 관리'
    return {'family':family,'productId':identifier,'registryRevision':snapshot['revision'],'previous':previous,
            'current':resolve(bank,family,identifier),'contract':contract,'reason':data['reason'],
            'effectiveDate':data['effectiveDate'],'clockDate':clock_date(bank).isoformat(),
            'scheduled':effective>clock_date(bank),'notice':NOTICE}


def route(bank,path,data):
    if path=='product-admin-list':return listing(bank)
    if path=='product-admin-detail':return details(bank,data['family'],data['productId'])
    if path=='product-revision-preview':return bank.preview(path,proposal(bank,data))
    snapshot=store(bank)
    require(data['registryRevision']==snapshot['revision'],'상품 관리 이력이 바뀌었습니다. 다시 확인해 주세요.',409)
    revision=next((r for r in snapshot['items'] if r['id']==data['revisionId']),None)
    require(revision,'상품 개정 기록을 찾을 수 없습니다.',404)
    require(revision['id'] not in {c['revisionId'] for c in snapshot['cancellations']},'이미 취소한 개정입니다.',409)
    require(revision['effectiveDate']>clock_date(bank).isoformat(),'아직 적용일이 오지 않은 개정만 예약 취소할 수 있습니다.',409)
    return bank.preview(path,{'revision':revision,'registryRevision':snapshot['revision'],'reason':data['reason'],
                              'clockDate':clock_date(bank).isoformat(),'notice':NOTICE})


def confirm(bank,path,data):
    snapshot=store(bank)
    require(snapshot['revision']==data['registryRevision'] and clock_date(bank).isoformat()==data['clockDate'],'상품 이력이나 모의 날짜가 바뀌었습니다. 다시 확인해 주세요.',409)
    if path=='product-revision-confirm':
        item={'id':uid(),'family':data['family'],'productId':data['productId'],'version':data['contract']['version'],
              'effectiveDate':data['effectiveDate'],'contract':data['contract'],'reason':data['reason'],'at':stamp(),'by':bank.user.id}
        body={**snapshot,'revision':snapshot['revision']+1,'items':[*snapshot['items'],item]}
        result={**item,'scheduled':data['scheduled']}
    else:
        revision=data['revision']
        require(revision['effectiveDate']>clock_date(bank).isoformat(),'적용일이 지난 개정은 새 개정으로 바꿔 주세요.',409)
        cancellation={'revisionId':revision['id'],'reason':data['reason'],'at':stamp(),'by':bank.user.id}
        body={**snapshot,'revision':snapshot['revision']+1,'cancellations':[*snapshot['cancellations'],cancellation]}
        result={**cancellation,'canceled':True}
    row=bank.s.get(Meta,KEY)
    if row:row.body=body
    else:bank.s.add(Meta(key=KEY,body=body))
    return {**result,'registryRevision':body['revision']}
