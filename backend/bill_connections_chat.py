"""Owner-scoped exact bill connection actions and source facts; never model-written amounts."""
import re
from .domain import won


def chat(bank,text):
    from .bill_connections import listing,registry
    from .everyday_chat import request
    if re.fullmatch(r'(?:내\s*)?(?:납부\s*기관(?:\s*연결)?|자동\s*납부)\s*(?:목록|현황)(?:\s*(?:알려\s*줘|보여\s*줘))?',text):
        data=listing(bank)
        lines=[c['alias']+' · '+c['billerName']+' · '+c['customerNumberMasked']+' · '+c['status']+' · 자동 납부 '+('켜짐' if c['automatic'] else '꺼짐')+' · 월 한도 '+won(c['monthlyLimit']) for c in data['connections']]
        return {'text':('\n'.join(lines) or '연결한 가상 납부 기관이 없습니다.')+'\n'+data['notice'],'everydayPage':'납부 기관 연결'}
    pulling=re.fullmatch(r'(.+?)\s+(?:이번\s*달\s*)?(?:가상\s*)?고지서(?:를)?\s*불러\s*와\s*줘',text)
    stopping=re.fullmatch(r'(.+?)\s+자동\s*납부(?:를)?\s*(?:꺼\s*줘|중지해\s*줘)',text)
    disconnect=re.fullmatch(r'(.+?)\s+(?:납부\s*)?기관\s*연결(?:을)?\s*해지해\s*줘',text)
    matched=pulling or stopping or disconnect
    if matched:
        candidates=[c for c in registry(bank)['items'] if c['status']=='연결 중' and matched[1].strip() in {c['alias'],c['id']}]
        if len(candidates)==1:
            c=candidates[0]
            if pulling:return request('bill-sync-preview',{'connectionIds':[c['id']]},'실제 기관 조회가 아닌 합성 고지서입니다. 새 청구서와 자동 납부 예약 대상을 확인해 주세요.','납부 기관 연결')
            if disconnect:return request('bill-connection-stop-preview',{'id':c['id'],'revision':c['revision'],'reason':'채팅에서 명시한 기관 연결 해지'},'기관 연결 해지와 함께 취소할 미실행 자동 예약을 확인해 주세요.','납부 기관 연결')
            if not c['automatic']:return {'text':'이 기관의 자동 납부는 이미 꺼져 있습니다. 별도 수동 예약은 납부 화면에서 확인해 주세요.','everydayPage':'납부 기관 연결'}
            return request('bill-connection-update-preview',{**{k:c[k] for k in ('id','revision','alias','accountId','monthlyLimit')},'automatic':False,'reason':'채팅에서 명시한 자동 납부 중지'},'자동 납부를 끄고 미실행 자동 예약을 취소할 대상을 확인해 주세요.','납부 기관 연결')
        return {'text':'내 납부 기관 연결의 정확한 표시 이름 또는 연결 ID를 한 개 지정해 주세요. 같은 이름이 여러 개면 연결 화면에서 선택해 주세요.','everydayPage':'납부 기관 연결'}
    original=re.fullmatch(r'(.+?)\s+청구서\s*(원본|정정\s*이력)(?:\s*(?:알려\s*줘|보여\s*줘))?',text)
    if original:
        from .bill_payments import listing as bills
        found=[r for r in bills(bank)['bills'] if original[1].strip() in {r['reference'],r['name']}]
        if len(found)!=1:return {'text':'원본을 확인할 내 청구서 이름 또는 청구 번호를 한 개 지정해 주세요.','everydayPage':'납부'}
        b=found[0]
        if original[2]!='원본':
            details=b.get('corrections',[])
            if not details:return {'text':'이 청구서의 정정 기록이 없습니다.','everydayPage':'납부'}
            prior=details[-1]
            return {'text':b['name']+' · 정정 '+str(len(details))+'회\n현재 금액 '+won(b['amount'])+' · 납기 '+b['dueDate']
                    +' · '+b['status']+'\n직전 금액 '+won(prior['amount'])+' · 납기 '+prior['dueDate']
                    +'\n최근 정정 사유 '+prior['reason'],
                    'billSourceId':b['sourceId'],'previousBillSourceId':prior['sourceId'],'everydayPage':'납부'}
        if not b.get('sourceId'):return {'text':'기본 가상 예시 청구서에는 가져온 원본 파일이 없습니다. 납부 화면의 예시 금액과 별도 확인증을 사용하세요.','everydayPage':'납부'}
        text=b['name']+' · '+b['reference']+' · 청구 금액 '+won(b['amount'])+' · 납기 '+b['dueDate']+'\n원본 '+b['sourceFilename']
        if b.get('sourceLineStart'):text+=' · CSV '+str(b['sourceLineStart'])+'~'+str(b['sourceLineEnd'])+'줄'
        text+='\n파일 지문 '+b['sourceId']+'\n실제 기관의 발급/수납 확인이 아닌 로컬 가상 청구서 기록입니다.'
        return {'text':text,'billSourceId':b['sourceId'],'everydayPage':'납부'}
    if re.search(r'(?:납부\s*기관|자동\s*납부).*(?:연결|변경|켜|등록|해지|중지)',text):
        return {'text':'납부 기관 연결 화면에서 내 기관·시연 고객번호·출금 계좌·자동 납부 한도를 확인해 주세요. 연결하거나 한도를 바꿀 때와 청구서를 가져올 때 각각 별도 승인이 필요합니다.','everydayPage':'납부 기관 연결'}
    return None
