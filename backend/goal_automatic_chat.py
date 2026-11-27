"""Closed grammar: never infer an account, date or consent from a model."""
import re

from .domain import won


def chat(bank, text):
    from .everyday_chat import account_id, amount, request
    from .goals import listing
    if not re.search(r'자동\s*(?:모으기|저축)|매달.*(?:목표|모아|모으)|목표.*매달', text):
        return None
    goals = [g for g in listing(bank)['goals'] if g['status'] != '종료']
    if re.fullmatch(r'(?:목표저축\s*)?자동모으기\s*(?:현황|목록|알려줘|보여줘)', text):
        lines = [g['name']+' · '+(g['automatic']['status']+' · '+won(g['automatic']['amount'])+' · 다음 '+str(g['automatic']['nextDate'] or '예정 없음') if g['automatic'] else '미등록') for g in goals]
        return {'text':'\n'.join(lines) or '진행 중인 목표저축이 없습니다.', 'everydayPage':'목표저축'}
    stop = re.fullmatch(r'(.+?)\s+자동모으기\s+중지해\s*줘', text)
    register = re.fullmatch(r'(.+?)에서\s+(.+?)에\s+매달\s+([\d,\s만천]+원)씩\s+(\d{4}-\d{2}-\d{2})부터\s+(\d{1,2})회\s+자동모으기\s+(?:등록|변경)해\s*줘', text)
    if stop or register:
        name = (stop[1] if stop else register[2]).strip()
        found = [g for g in goals if name in {g['id'], g['name']}]
        if len(found) == 1:
            goal = found[0]
            data = {'id':goal['id'], 'revision':goal['automatic']['revision'] if goal['automatic'] else 0,
                    'reason':'상담에서 명시 요청 · '+text}
            if stop:
                return request('goal-auto-stop-preview',data,'앞으로의 매달 자동모으기 중지 내용을 확인해 주세요.','목표저축')
            source, value = account_id(bank,register[1].strip()), amount(register[3])
            if source and value and 1 <= int(register[5]) <= 60:
                data.update(accountId=source,amount=value,firstDate=register[4],remainingRuns=int(register[5]))
                return request('goal-auto-preview',data,'승인할 출금 계좌·월 금액·시작일·횟수를 확인해 주세요. 등록만으로 출금하지 않습니다.','목표저축')
    return {'text':'자동모으기는 목표 상세에서 계좌·금액·첫 날짜·횟수를 확인하고 승인해 주세요. 상담 예: 연결 계좌에서 여행 자금에 매달 1만 원씩 2026-12-01부터 3회 자동모으기 등록해줘. 중지는 여행 자금 자동모으기 중지해줘. 조건부·부정·생략한 조건으로는 등록하지 않습니다.', 'everydayPage':'목표저축'}
