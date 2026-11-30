"""Explicit, inspectable tool routing for the new owned retail services."""
import re
from .checking import PRIMARY, default_id, listing as accounts
from .domain import won


def account_id(bank, name):
    if name in {'기본 계좌','기본계좌'}: return default_id(bank)
    if name in {'연결 계좌','연결계좌'}: return PRIMARY
    found=[r['id'] for r in accounts(bank)['accounts'] if r['status']=='사용 중' and name in {r['id'],r['name']}]
    return found[0] if len(found)==1 else None


def amount(text):
    from .ai.workflow import invalid_money_literal, money_in_text
    values=money_in_text(text)
    return values[0] if len(values)==1 and not invalid_money_literal(text,values) and values[0]<=100000000 else None


def request(operation,data,text,page):
    return {'_everydayRequest':{'operation':operation,'data':data},'text':text,'everydayPage':page}


def chat(bank,text):
    if bank.role!='personal': return None
    text=text.strip().rstrip('.!?')
    from .schedule_management import chat as schedule_management_chat
    if answer := schedule_management_chat(bank, text):
        return answer
    from .savings_link import chat as savings_link_chat
    if answer := savings_link_chat(bank, text):
        return answer
    from .next_banking import chat as next_banking_chat
    if answer := next_banking_chat(bank, text):
        return answer
    from .retail_services import chat as retail_chat
    if retail_answer := retail_chat(bank, text):
        return retail_answer
    from .cards import service_chat
    if card_answer := service_chat(bank, text):
        return card_answer
    number_request = re.fullmatch(r"(?:내\s+)?(?:(.+?)\s+)?계좌\s*번호(?:를|가)?\s*(?:알려\s*줘|보여\s*줘|확인|조회|뭐야)?", text)
    if number_request:
        from .checking import view
        name = number_request[1]
        identifier = account_id(bank, name) if name else default_id(bank)
        if not identifier:
            return {'text':'사용 중인 내 계좌 이름을 정확히 입력해 주세요.','everydayPage':'입출금계좌 관리'}
        account = view(bank, identifier)
        return {'text':account['name']+' · 시연 계좌번호 '+account['number'],'everydayPage':'입출금계좌 관리'}
    opening = re.fullmatch(r'입출금계좌\s*["“]([^"”]{1,40})["”](?:로|라는\s*이름으로)?\s*개설(?:해\s*줘|\s*미리보기)', text)
    if opening:
        name = opening[1].strip()
        if not name:
            return {'text':'새 계좌의 이름을 입력해 주세요.','everydayPage':'입출금계좌 관리'}
        active = [account for account in accounts(bank)['accounts'] if account['status'] == '사용 중']
        if any(account['name'] == name for account in active):
            return {'text':'이미 사용 중인 계좌 이름입니다. 다른 이름을 지정해 주세요.','everydayPage':'입출금계좌 관리'}
        return request('checking-open-preview',{'name':name},'새 입출금계좌 이름과 개설 내용을 확인해 주세요.','입출금계좌 관리')
    if re.fullmatch(r"입출금계좌\s*(?:개설|추가)(?:해\s*줘|\s*미리보기)?", text):
        return {'text':'새 계좌 이름을 따옴표 안에 입력해 주세요. 예: 입출금계좌 “생활비 통장” 개설해줘.','everydayPage':'입출금계좌 관리'}
    # Saving towards a goal can describe a product search, without requesting a goal-pocket action.
    product_lookup = re.search(r'상품|적금|예금', text) and re.search(r'추천|비교|어떤|뭐|(?:상품|적금|예금)(?:을|를)?\s*(?:알려|보여|찾아)|(?:금리|이자).*(?:얼마|알려|보여)', text)
    goal_action = re.search(r'자동\s*(?:모으기|저축)|모아\s*줘|꺼내\s*줘|중지|해지|납부|이체|옮겨|등록', text)
    if product_lookup and not goal_action:
        return None
    from .financial_calendar import chat as calendar_chat
    if calendar_answer:=calendar_chat(bank,text):return calendar_answer
    from .account_connections import chat as connections_chat
    if connection_answer:=connections_chat(bank,text):return connection_answer
    from .goal_automatic_chat import chat as goal_auto_chat
    if auto_answer:=goal_auto_chat(bank,text):return auto_answer
    from .bill_connections_chat import chat as bill_connection_chat
    if connected_bill:=bill_connection_chat(bank,text):return connected_bill
    from .account_routing_chat import chat as routing_chat
    if routed:=routing_chat(bank,text):return routed
    balance=re.fullmatch(r'(.+?)(?:의)?\s+잔액(?:\s*(?:알려\s*줘|조회|보여\s*줘))?',text)
    if balance:
        identifier=account_id(bank,balance[1].strip())
        if identifier:
            from .checking import view
            a=view(bank,identifier)
            return {'text':a['name']+' · 가상 잔액 '+won(a['balance'])+' · '+a['number'],'everydayPage':'입출금계좌 관리'}
    movement=re.fullmatch(r'(.+?)에서\s+(.+?)(?:으로|로)\s+([\d,\s만천]+원)\s*(?:옮겨\s*줘|이동해\s*줘)',text)
    if movement:
        source,destination=(account_id(bank,movement[i].strip()) for i in (1,2))
        value=amount(movement[3])
        if not source or not destination or not value:
            return {'text':'내 계좌의 정확한 이름과 한 개의 정수 원화 금액을 지정해 주세요. 예: 연결 계좌에서 생활비 통장으로 10만 원 옮겨줘.','everydayPage':'입출금계좌 관리'}
        return request('own-move-preview',{'fromAccountId':source,'toAccountId':destination,'amount':value,'memo':''},'내 계좌 사이 이동 내용을 확인해 주세요.','입출금계좌 관리')
    if re.search(r'내\s*(?:입출금)?계좌\s*(?:목록|전체)|입출금계좌\s*(?:목록|모두)',text):
        d=accounts(bank)
        return {'text':'입출금계좌 합계 '+won(d['totalBalance'])+'\n'+'\n'.join(r['name']+' · '+won(r['balance'])+(' · 기본 계좌' if r['isDefault'] else '') for r in d['accounts'] if r['status']=='사용 중')+'\n'+d['notice'],'everydayPage':'입출금계좌 관리'}
    if re.search(r'만기\s*알림',text):
        from .maturity_alerts import listing
        d=listing(bank)
        return {'text':'만기 알림 '+('사용 중' if d['settings']['enabled'] else '꺼짐')+' · '+', '.join(str(v)+'일 전' for v in d['settings']['leadDays'])+'\n'+('\n'.join(r['name']+' · '+r['maturityDate']+' 만기' for r in d['upcoming']) or '운용 중인 예적금이 없습니다.')+'\n'+d['notice'],'everydayPage':'만기 알림'}
    bill_context=bool(re.search(r'요금|관리비|청구서|납부',text))
    if bill_context:
        from .bill_payments import listing
        d=listing(bank)
        pay=re.fullmatch(r'(?:(.+?)에서\s+)?(.+?)\s+납부해\s*줘',text)
        if pay:
            found=[b for b in d['bills'] if pay[2].strip() in {b['name'],b['reference']}]
            source=account_id(bank,pay[1].strip()) if pay[1] else (found[0].get('accountId') if len(found)==1 else None) or default_id(bank)
            if len(found)!=1 or not source:
                return {'text':'내 청구서의 정확한 이름과 출금 계좌를 지정해 주세요. 예: 가상 전기요금 납부해줘. 같은 이름이 여러 달이면 청구 번호를 지정해 주세요.','everydayPage':'납부'}
            return request('bill-pay-preview',{'id':found[0]['id'],'accountId':source,'scheduledDate':None},'가상 청구서의 금액과 출금 계좌를 확인해 주세요.','납부')
        if re.search(r'청구서|미납|납부\s*(?:내역|목록)|요금\s*(?:조회|알려|보여)',text) and not re.search(r'납부해|예약해|내줘',text):
            return {'text':'미납·예약 청구 금액 '+won(d['unpaidTotal'])+'\n'+('\n'.join(b['reference']+' · '+b['name']+' '+won(b['amount'])+' · '+b['status'] for b in d['bills']) or '불러온 가상 청구서가 없습니다. 납부 화면에서 이번 달 예시 3종을 확인해 불러오세요.'),'everydayPage':'납부'}
        if re.search(r'납부|내줘',text):
            return {'text':'청구서의 정확한 이름으로 납부를 요청해 주세요. 조건부·부정·예약 요청은 출금하지 않습니다. 예약 납부는 납부 화면에서 날짜와 계좌를 확인해 주세요.','everydayPage':'납부'}
    goal_move=re.fullmatch(r'(.+?)(?:에|에서)\s+([\d,\s만천]+원)\s*(모아\s*줘|꺼내\s*줘)',text)
    if goal_move:
        from .goals import listing
        name=goal_move[1].strip()
        found=[g for g in listing(bank)['goals'] if g['status']!='종료' and name in {g['name'],g['id']}]
        value=amount(goal_move[2])
        if len(found)!=1 or not value: return {'text':'목표의 정확한 이름과 한 개의 정수 원화 금액을 지정해 주세요. 예: 여행 자금에 2만 원 모아줘.','everydayPage':'목표저축'}
        return request('goal-move-preview',{'id':found[0]['id'],'accountId':default_id(bank),'amount':value,'direction':'deposit' if goal_move[3].startswith('모아') else 'withdraw'},'목표저축과 기본 계좌 사이 이동 내용을 확인해 주세요.','목표저축')
    if re.search(r'목표\s*저축|모으기|꺼내기',text):
        from .goals import listing
        d=listing(bank)
        return {'text':'목표저축 보관액 '+won(d['heldTotal'])+'\n'+('\n'.join(g['name']+' · '+won(g['balance'])+' / '+won(g['target'])+' · '+str(g['progressPercent'])+'%' for g in d['goals'] if g['status']!='종료') or '진행 중인 목표가 없습니다.')+'\n'+d['notice'],'everydayPage':'목표저축'}
    # Keep unsupported internal movement wording away from generic external transfers.
    if re.search(r'계좌\s*(?:사이|간)|내\s*계좌.*(?:옮|이동)|목표.*(?:모아|꺼내)',text):
        return {'text':'계좌나 목표의 정확한 이름과 금액을 한 가지씩 지정해 주세요. 확인 전에는 금액을 이동하지 않습니다.','everydayPage':'입출금계좌 관리'}
    return None
