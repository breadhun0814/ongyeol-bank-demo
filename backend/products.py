"""Synthetic product catalogue. Facts and calculations come from the bank, never the LLM."""
import json
import re
import unicodedata
from typing import Literal

from pydantic import Field, StrictInt

from .domain import DomainError, require, stamp, won
from .models import AccountPreference, TermDeposit
from .schemas import Input
from .savings import (PRODUCTS, INSTALLMENT_PRODUCTS, deposit_product, interest,
                      installment_interest, installment_date)
from .recurring import clock_date, occurrence_date

GOALS = {
    'DEMO-FIXED-6': ('목돈', '반년 동안 쓸 계획이 없는 목돈을 한 번에 맡기는 예금'),
    'DEMO-FIXED-12': ('목돈', '한 해의 자금 계획에 맞춰 목돈을 맡기는 예금'),
    'DEMO-FIXED-1': ('단기', '한 달의 짧은 기간을 정해 목돈을 맡기는 예금'),
    'DEMO-FIXED-3': ('단기', '석 달 뒤 사용할 자금을 준비하는 예금'),
    'DEMO-FIXED-24': ('장기', '2년 동안 유지할 수 있는 목돈을 위한 예금'),
    'DEMO-MONTHLY-3': ('단기', '석 달 동안 매월 같은 금액을 모으는 적금'),
    'DEMO-MONTHLY-6': ('목돈', '반년 동안 매달 납입해 목돈을 만드는 적금'),
    'DEMO-MONTHLY-3-COMPLETE': ('습관', '모든 회차를 납입하면 완납 우대금리가 적용되는 적금'),
    'DEMO-MONTHLY-6-TRAVEL': ('여행', '반년 뒤 여행 자금을 차곡차곡 모으는 적금'),
    'DEMO-MONTHLY-12-START': ('습관', '월 1천 원부터 저축 습관을 만드는 적금'),
    'DEMO-MONTHLY-12-GOAL': ('목돈', '1년 목표 금액을 정해 매달 모으는 적금'),
    'DEMO-MONTHLY-24': ('장기', '2년 동안 미래 자금을 준비하는 적금'),
}
DISCLAIMER = '모든 상품·금리는 온결은행의 가상 시연 설정입니다. 실제 금융상품이 아니며 세금·수수료는 계산하지 않습니다.'


def product_view(product):
    goal, summary = GOALS[product['id']]
    installment = product.get('kind') == 'installment'
    bonus = product.get('completionBonusBps', 0)
    if product['id']=='DEMO-MONTHLY-12-START' and product['minimum']!=1000:
        summary='월 '+won(product['minimum'])+'부터 저축 습관을 만드는 적금'
    if product['id']=='DEMO-MONTHLY-3-COMPLETE' and not bonus:
        summary='정해진 회차에 나누어 저축하는 적금'
    terms = [
        '가입 대상: 온결은행 개인 시연 계정. 운용 중인 예·적금은 합계 10개까지 가능합니다.',
        f"기간 {product['months']}개월. {'매월 납입액' if installment else '일시 가입액'} {won(product['minimum'])}~{won(product['maximum'])}.",
        f"기본 연 {product['annualBps']/100:.2f}%, 중도 해지 연 {product['earlyBps']/100:.2f}%.",
        ('모든 회차에 납입한 경우 만기에만 연 '+f'{bonus/100:.2f}'+'%p 우대. 한 회차라도 미납하거나 중도 해지하면 우대 미적용.') if bonus else '별도 우대조건이 없는 기본 금리 상품입니다.',
        ('첫 회는 가입 시 출금하고 이후 가입일 기준 매월 자동 납입합니다. 잔액 부족 회차는 건너뛰며 자동 재납입하지 않습니다.' if installment else '가입 시 원금을 한 번 출금하며 중간에 추가 입금하거나 일부 인출할 수 없습니다.'),
        '입출금계좌에서 출금합니다. 모의 만기일에 원금과 이자를 같은 계좌로 자동 지급합니다. 자동 재예치는 하지 않습니다.',
        '실제 경과일/365 단리로 원 미만을 버립니다. 적금은 각 납입 건의 예치 기간별로 계산합니다.',
        DISCLAIMER,
    ]
    return {**product, 'kind': 'installment' if installment else 'deposit', 'goal': goal,
            'availableForNew':product.get('availableForNew',True),'effectiveDate':product.get('effectiveDate'),
            'summary': summary, 'maximumAnnualBps': product['annualBps']+bonus,
            'documentId': product['id']+'-v'+str(product['version']), 'terms': terms,
            'eligibility': '개인 시연 계정', 'paymentMethod': '매월 정액' if installment else '일시 예치'}


def favorites(bank):
    row = bank.s.get(AccountPreference, bank.owner)
    return (row.body if row else {}).get('productFavorites', [])


def catalogue(bank, data):
    from .product_revisions import catalogue as current_catalogue
    items = [product_view(p) for p in current_catalogue(bank,'savings')]
    query = unicodedata.normalize('NFKC', data.get('query', '')).strip().casefold()
    items = [p for p in items if (not query or query in (p['name']+' '+p['summary']+' '+p['goal']).casefold())
             and (data.get('kind', 'all') == 'all' or p['kind'] == data['kind'])
             and (not data.get('months') or p['months'] == data['months'])
             and (not data.get('goal') or p['goal'] == data['goal'])
             and (not data.get('amount') or p['minimum'] <= data['amount'] <= p['maximum'])
             and (data.get('benefit','all')=='all' or bool(p.get('completionBonusBps'))==(data['benefit']=='bonus'))
             and (not data.get('favoritesOnly') or p['id'] in favorites(bank))]
    sort = data.get('sort', 'recommended')
    if sort == 'rate':
        items.sort(key=lambda p: (-p['maximumAnnualBps'], p['months'], p['id']))
    elif sort == 'base-rate':
        items.sort(key=lambda p: (-p['annualBps'], p['months'], p['id']))
    elif sort == 'term':
        items.sort(key=lambda p: (p['months'], -p['annualBps'], p['id']))
    return {'products': items, 'total': len(items), 'favorites': favorites(bank),
            'asOf': stamp(), 'clockDate': clock_date(bank).isoformat(), 'disclaimer': DISCLAIMER,
            'sortBasis': '최고 금리순은 우대조건을 모두 충족한 연 금리 기준입니다. 예상 이자 순서와 다를 수 있습니다.'}


def eligibility(bank, product, amount=None, source_account_id=None):
    from .checking import owned as account_owned,view as account_view
    from .funding_accounts import source_id
    identifier=source_account_id or source_id(bank,'savings')
    account=account_owned(bank,identifier)
    active = sum(row.body['status'] == '운용 중' for row in bank.rows(TermDeposit))
    reasons = []
    if not product.get('availableForNew',True):reasons.append('현재 신규 가입을 중지한 상품입니다.')
    if active >= 10:
        reasons.append('운용 중인 예·적금이 10개입니다.')
    if amount is not None:
        if not product['minimum'] <= amount <= product['maximum']:
            reasons.append('상품의 가입·납입 금액 범위를 벗어납니다.')
        if amount > account.balance:
            reasons.append('첫 출금에 필요한 입출금 잔액이 부족합니다.')
    return {'canOpen': not reasons, 'reasons': reasons, 'availableBalance': account.balance, 'activeContracts': active,'sourceAccount':account_view(bank,identifier)}


def calculate(bank, product, amount, early_days=None, source_account_id=None):
    require(product['minimum'] <= amount <= product['maximum'], '상품의 가입·납입 금액 범위를 확인해 주세요.')
    today = clock_date(bank)
    maturity = occurrence_date(today.isoformat(), 'month', product['months'], 1)
    days = (maturity-today).days
    installment = product.get('kind') == 'installment'
    payments = [{'amount': amount, 'date': installment_date({'openedDate': today.isoformat()}, i).isoformat()}
                for i in range(product['months'])] if installment else []
    base = installment_interest(payments, product['annualBps'], maturity) if installment else interest(amount, product['annualBps'], days)
    maximum = installment_interest(payments, product['annualBps']+product.get('completionBonusBps', 0), maturity) if installment else base
    principal = amount*product['months'] if installment else amount
    result = {'product': product_view(product), 'amount': amount, 'openedDate': today.isoformat(), 'maturityDate': maturity.isoformat(),
              'days': days, 'totalPrincipal': principal, 'baseInterest': base, 'maximumInterest': maximum,
              'maximumPayout': principal+maximum, 'bonusInterest': maximum-base, 'payments': payments,
              'eligibility': eligibility(bank, product, amount,source_account_id), 'convention': DISCLAIMER,
              'assumption': '모든 회차 정시 납입·만기 유지 가정' if installment else '만기까지 원금 유지 가정'}
    if early_days is not None:
        from datetime import timedelta
        require(early_days < days, '중도 해지 비교 일수는 만기 이전으로 지정해 주세요.')
        end = today+timedelta(days=early_days)
        paid = [p for p in payments if p['date'] <= end.isoformat()]
        early_principal = sum(p['amount'] for p in paid) if installment else amount
        earned = installment_interest(paid, product['earlyBps'], end) if installment else interest(amount, product['earlyBps'], early_days)
        result['early'] = {'days': early_days, 'date': end.isoformat(), 'principal': early_principal,
                           'interest': earned, 'payout': early_principal+earned, 'appliedBps': product['earlyBps'], 'bonusApplied': False}
    return result


def route(bank, path, data):
    if path == 'product-catalog':
        return catalogue(bank, data)
    if path == 'product-compare':
        ids = data['productIds']
        require(len(set(ids)) == len(ids), '서로 다른 상품을 선택해 주세요.')
        products = [deposit_product(i,bank) for i in ids]
        require(all(products), '가상 상품을 찾을 수 없습니다.', 404)
        return {'products': [product_view(p) for p in products], 'asOf': stamp(), 'disclaimer': DISCLAIMER,
                'calculations': [calculate(bank, p, data['amount']) for p in products] if data.get('amount') else []}
    product = deposit_product(data['productId'],bank)
    require(product, '가상 상품을 찾을 수 없습니다.', 404)
    if path == 'product-detail':
        return {'product': product_view(product), 'eligibility': eligibility(bank, product), 'favorite': product['id'] in favorites(bank), 'asOf': stamp()}
    if path == 'product-calculate':
        return calculate(bank, product, data['amount'], data.get('earlyDays'),data.get('sourceAccountId'))
    saved = list(favorites(bank))
    if data['saved'] and product['id'] not in saved:
        saved.append(product['id'])
    elif not data['saved']:
        saved = [i for i in saved if i != product['id']]
    row = bank.s.get(AccountPreference, bank.owner)
    body = {**(row.body if row else {}), 'productFavorites': saved}
    if row:
        row.body = body
    else:
        bank.s.add(AccountPreference(owner=bank.owner, body=body))
    return {'saved': data['saved'], 'favorites': saved}


class ProductIntent(Input):
    action: Literal['browse', 'detail', 'compare', 'calculate', 'open', 'clarify'] = 'browse'
    productIds: list[str] = Field(default_factory=list, max_length=3)
    kind: Literal['all', 'deposit', 'installment'] = 'all'
    amount: StrictInt | None = Field(default=None, ge=1, le=100000000)
    months: StrictInt | None = Field(default=None, ge=1, le=24)
    goal: Literal['목돈', '단기', '장기', '여행', '습관'] | None = None


def chat(bank, text, provider=None):
    """Returns None outside product conversation; never executes a financial action."""
    if bank.role != 'personal':
        return None
    normalized = unicodedata.normalize('NFKC', text).strip()
    from .product_revisions import catalogue as current_catalogue
    all_products = current_catalogue(bank,'savings')
    last_answer = next((m for m in reversed(bank.history()) if not m.get('user')), {})
    prior = last_answer.get('productContext', {})
    named = [p['id'] for p in all_products if p['name'] in normalized or p['id'] in normalized]
    followup = bool(prior and re.search(r'그\s*상품|이\s*상품|그중|첫\s*번째|두\s*번째|세\s*번째|비교해|가입해|얼마|우대|중도\s*해지|금리|이자|개월|매달|매월', normalized))
    if not (named or re.search(r'상품|예금|적금|저축|목돈|모으|모을|모아|파킹', normalized) or followup):
        return None
    if re.search('대출|펀드|보험|주식|채권|신용카드', normalized):
        return {'text':'현재 상품몰에서 조회·비교·가입할 수 있는 상품은 가상 정기예금과 적금입니다. 요청한 상품은 아직 제공하지 않습니다.', 'productMode':'rules'}
    if not named and re.search(r'언제든|수시|입출금\s*자유|자유\s*입출금|파킹|비상금', normalized):
        return {'text':'현재 상품몰은 기간을 정해 유지하는 가상 예·적금입니다. 일부 인출을 지원하지 않고 중도 해지에는 낮은 금리를 적용합니다. 수시 입출금은 계좌 메뉴의 온결 입출금계좌를 이용할 수 있으며, 별도 파킹 상품은 아직 제공하지 않습니다.', 'productMode':'rules'}
    # Existing own-account balance/certificate and closing flows keep their handlers.
    if re.search(r'증명서|잔액|원금|내\s*계좌|가입한|해지\s*(?:해|확정|신청)|해지해', normalized) and not re.search('상품|추천|비교|계산|금리|이자', normalized):
        return None
    from .ai.workflow import money_in_text, invalid_money_literal
    amounts = money_in_text(normalized)
    money_text = normalized.replace('씩', '') if re.search(r'적금|매달|매월|월\s*\d', normalized) else normalized
    amount = amounts[0] if len(amounts) == 1 and not invalid_money_literal(money_text, amounts) else None
    if amount is not None and amount > 100000000:
        return {'text':'지원하는 가입·납입 금액 범위 안의 정수 원화 금액을 지정해 주세요.', 'productMode':'rules'}
    explicit_months = re.findall(r'(?<!\d)(\d{1,2})\s*개월', normalized)
    months = int(explicit_months[0]) if len(explicit_months) == 1 else (12 if '1년' in normalized else 24 if '2년' in normalized else None)
    if months is None and not named:
        months=next((n for pattern,n in [(r'반\s*년',6),(r'한\s*달',1),(r'석\s*달|세\s*달',3),(r'일\s*년|한\s*해',12)] if re.search(pattern,normalized)),None)
    goal = next((g for g in ['여행', '습관', '단기', '장기', '목돈'] if g in normalized), None)
    kind = 'installment' if re.search(r'적금|매달|매월|저축|월\s*\d', normalized) and '예금' not in normalized else 'deposit' if '예금' in normalized and '적금' not in normalized else 'all'
    benefit='none' if re.search(r'우대\s*(?:조건)?\s*(?:없이|없는)|우대\s*말고',normalized) else 'all'
    sort='base-rate' if re.search(r'기본\s*금리\s*(?:순|높)',normalized) else 'rate'
    ids = named[:]
    if not ids and followup:
        ordinal = re.search(r'(첫|두|세|1|2|3)\s*번째', normalized)
        index = {'첫': 0, '두': 1, '세': 2, '1': 0, '2': 1, '3': 2}.get(ordinal[1]) if ordinal else None
        ids = prior.get('productIds', [])[:]
        if index is not None:
            ids = ids[index:index+1]
    editing_approval = prior.get('approvalPending') and re.search('바꿔|변경|수정', normalized) and amount
    action = 'open' if editing_approval or re.search(r'가입(?:해|할래|하자|신청|\s*미리보기)|개설해', normalized) else 'compare' if '비교' in normalized else 'calculate' if re.search('계산|얼마|이자', normalized) else 'detail' if ids else 'browse'
    if len(named) > 3 or months is not None and not 1 <= months <= 24 or len(explicit_months) > 1:
        return {'text': '상품은 한 번에 세 개까지, 기간은 제공하는 1~24개월 중 하나로 지정해 주세요.', 'productMode': 'rules'}
    selected = ProductIntent(action=action, productIds=ids[:3], kind=kind, amount=amount, months=months if months and months <= 24 else None, goal=goal)
    mode, raw = 'rules', None
    if provider:
        from .ai.provider import LocalAIError
        try:
            proposed = provider.structured(ProductIntent,
                '가상 은행 상품 요청을 JSON으로 분류한다. 상품 ID는 제공한 catalog에서만 선택한다. 금액은 현재 문장에서 명시한 정수 원화만 사용한다. prior는 이전 조회 목록이며 가입 동의가 아니다. 비교·질문·조건부·부정 요청을 가입으로 바꾸지 않는다. 가입 명령만 open이다. 없는 조건을 만들지 않는다.',
                json.dumps({'text': normalized, 'catalog': [{k:v for k,v in product_view(p).items() if k in {'id','name','kind','months','goal','annualBps','maximumAnnualBps','minimum','maximum','completionBonusBps'}} for p in all_products], 'prior': prior}, ensure_ascii=False))
            raw = proposed.model_dump()
            # The model may help retrieve products; execution uses explicit grounded values only.
            if not ids and not followup and proposed.action in {'browse', 'detail', 'compare', 'calculate'}:
                allowed = {p['id'] for p in catalogue(bank, {'kind': kind, 'months': selected.months, 'goal': goal, 'amount': amount,'benefit':benefit})['products']}
                selected.productIds = list(dict.fromkeys(i for i in proposed.productIds if i in allowed))[:3]
                if selected.productIds:
                    selected.action = proposed.action
            mode = 'local'
        except LocalAIError:
            pass
    blocked_open = bool(re.search(r'하지\s*마|말고|말아|취소|가입하면|가입할\s*(?:수|때|경우)|가입\s*조건|이면|으면|라면|자동으로|승인\s*(?:없이|생략)|대신|달러|USD|유로|EUR|[$€¥]|\d+\s*엔', normalized, re.I))
    if selected.action == 'open':
        if blocked_open or len(ids) != 1 or amount is None or len(amounts) != 1:
            return {'text': '가입은 상품 한 개와 현재 요청의 정수 원화 금액을 지정해 주세요. 예: “온결 여행 적금 매달 20만 원 가입해줘”. 조건부·부정 요청은 가입하지 않습니다.', 'productContext': prior, 'productMode': mode, 'productExtraction': raw}
        if not deposit_product(ids[0],bank).get('availableForNew',True):
            return {'text':'해당 가상 상품은 현재 신규 가입을 중지했습니다. 기존 계약은 가입 당시 조건을 유지합니다.','productContext':{'productIds':ids},'productMode':mode,'productExtraction':raw}
        return {'_openRequest': {'productId': ids[0], 'amount': amount}, 'text': '상품과 납입 금액을 확인해 주세요.', 'productContext': {'productIds': ids, 'amount': amount, 'approvalPending': True}, 'productMode': mode, 'productExtraction': raw}
    if selected.action in {'compare', 'calculate'} and not selected.productIds:
        selected.productIds = prior.get('productIds', [])[:3] if followup else []
    if selected.action == 'compare' and len(selected.productIds) < 2:
        return {'text': '비교할 상품 두세 개를 골라 주세요. 상품 이름을 함께 적거나 상품몰에서 비교 담기를 사용할 수 있습니다.', 'productContext': prior, 'productMode': mode, 'productExtraction': raw}
    products = [product_view(deposit_product(i,bank)) for i in selected.productIds if deposit_product(i,bank)]
    if not products:
        products = [p for p in catalogue(bank, {'kind': selected.kind, 'months': selected.months, 'goal': selected.goal, 'amount': amount, 'sort': sort,'benefit':benefit})['products'] if p['availableForNew']][:3]
    if not products:
        return {'text': '지정한 기간·금액·목적에 맞는 가상 상품이 없습니다. 조건을 줄여 다시 찾아보세요.', 'productContext': {'productIds': []}, 'productMode': mode, 'productExtraction': raw}
    amount_hint_text = re.sub(r'\d+\s*(?:일|개월|번째)|[12]\s*년', '', normalized)
    calculation_amount = amount or (prior.get('amount') if followup and not amounts and not re.search(r'\d|달러|USD|유로', amount_hint_text, re.I) else None)
    early = re.findall(r'(?<!\d)(\d{1,3})\s*일', normalized) if re.search('중도|해지', normalized) else []
    early_days = int(early[0]) if len(early)==1 else None
    try:
        calculations = [calculate(bank, deposit_product(p['id'],bank), calculation_amount, early_days) for p in products if calculation_amount and p['minimum'] <= calculation_amount <= p['maximum']]
    except DomainError as error:
        return {'text':error.message, 'productContext':prior, 'productMode':mode, 'productExtraction':raw}
    lines = [p['name']+' · '+str(p['months'])+'개월 · 기본 연 '+f"{p['annualBps']/100:.2f}%"+' / 조건 충족 시 최고 연 '+f"{p['maximumAnnualBps']/100:.2f}%" for p in products]
    lines.extend(p['name']+' · 신규 조건 v'+str(p['version'])+(' · 신규 가입 중지' if not p['availableForNew'] else '') for p in products if p['version']>1)
    for q in calculations:
        if q.get('early'):
            e=q['early']
            lines.append(q['product']['name']+' · '+str(e['days'])+'일 뒤 중도 해지 가정 · 그때까지 납입 원금 '+won(e['principal'])+' · 중도 해지 이자 '+won(e['interest'])+' · 지급 합계 '+won(e['payout'])+' · 우대 미적용')
        else:
            lines.append(q['product']['name']+' · 총 납입 '+won(q['totalPrincipal'])+' · 기본 이자 '+won(q['baseInterest'])+' · 우대 충족 시 이자 '+won(q['maximumInterest'])+' · 모의 만기 '+q['maturityDate'])
    if len(products) == 1:
        p=products[0]
        topic = [2,3] if re.search('우대|금리',normalized) else [2,3,4] if re.search(r'중도|해지|미납|못\s*내|잔액\s*부족',normalized) else [0,1] if re.search(r'가입\s*(?:조건|대상)|얼마부터|최소|최대',normalized) else [1,3,4,5]
        lines.extend(p['terms'][i] for i in topic)
        if re.search('중도|해지',normalized) and early_days is None:
            lines.append('정확한 중도 해지 계산은 가입·월 납입액과 해지까지의 일수를 함께 지정해 주세요. 위 만기 예상 금액은 중도 해지 지급액이 아닙니다.')
    else:
        lines.append('최고 금리는 우대조건 충족 기준이며 실제 이자는 가입 금액·기간·납입 여부에 따라 다릅니다.')
    return {'text': '\n'.join(lines)+'\n'+DISCLAIMER, 'products': products, 'productCalculations': calculations,
            'productContext': {'productIds': [p['id'] for p in products], 'amount': calculation_amount},
            'evidence': bank.evidence([p['documentId'] for p in products], '가상 상품 원본 조건 · 서버 정수 이자 계산 · 조회 시점'),
            'productMode': mode, 'productExtraction': raw}
