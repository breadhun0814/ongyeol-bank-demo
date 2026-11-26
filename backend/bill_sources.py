"""Reviewed local invoice sources, exact original bytes and owner-scoped duplicate protection."""
import base64
import binascii
import csv
import hashlib
import io
import json
import re
from datetime import date
from sqlalchemy import select,func
from .bill_connections import BILLERS,NOTICE,registry,find
from .checking import owned as account_owned,view as account_view,touch
from .domain import require,stamp,uid
from .models import BillInvoice,Meta
from .recurring import clock_date,occurrence_date

MAX_BYTES=65536
MAX_ROWS=30
MAX_SOURCES=120
HEADERS={'기관코드':'billerId','고객번호':'customerNumber','청구월':'billingMonth','금액':'amount','납기일':'dueDate','메모':'memo',
         **{k:k for k in ('billerId','customerNumber','billingMonth','amount','dueDate','memo')}}
NEEDED={'billerId','customerNumber','billingMonth','amount','dueDate'}


def source_key(bank,source_id):return 'bill-import-source:'+bank.owner+':'+source_id


def source_count(bank):return bank.s.scalar(select(func.count()).select_from(Meta).where(Meta.key.like('bill-import-source:'+bank.owner+':%')))


def source_index(bank):
    fields={'sourceId':Meta.body['sourceId'].as_string(),'filename':Meta.body['filename'].as_string(),'kind':Meta.body['kind'].as_string(),
            'bytes':Meta.body['bytes'].as_integer(),'at':Meta.body['at'].as_string(),'newCount':Meta.body['receipt']['count'].as_integer(),
            'duplicateCount':Meta.body['receipt']['duplicateCount'].as_integer(),'autoReserved':Meta.body['receipt']['autoReserved'].as_integer()}
    query=select(*(value.label(key) for key,value in fields.items())).where(Meta.key.like('bill-import-source:'+bank.owner+':%'),Meta.body['owner'].as_string()==bank.owner).order_by(Meta.body['at'].as_string().desc()).limit(MAX_SOURCES)
    return [dict(row._mapping) for row in bank.s.execute(query)]


def month(bank,value):
    try:start=date.fromisoformat(value+'-01')
    except ValueError:require(False,'실제 존재하는 청구월을 입력해 주세요.')
    today=clock_date(bank)
    require(0<=(today.year-start.year)*12+today.month-start.month<=11,'청구월은 모의 현재 월부터 지난 11개월 범위에서 지정해 주세요.')
    return start


def reference(bank,connection,period):
    identity='\0'.join([bank.owner,connection['billerId'],connection['customerNumber']])
    return 'LINK-'+hashlib.sha256(identity.encode()).hexdigest()[:20]+'-'+period


def decode(data):
    require(data['filename'].lower().endswith('.csv'),'CSV 파일을 선택해 주세요.')
    require('/' not in data['filename'] and '\\' not in data['filename'],'경로가 아닌 CSV 파일 이름을 사용해 주세요.')
    try:raw=base64.b64decode(data['content'],validate=True)
    except (binascii.Error,ValueError):require(False,'청구서 파일의 전송 형식을 확인해 주세요.')
    require(0<len(raw)<=MAX_BYTES,'청구서 CSV는 64KB 이내로 선택해 주세요.')
    try:text=raw.decode('utf-8-sig')
    except UnicodeDecodeError:require(False,'UTF-8 CSV 파일이 필요합니다. 화면의 CSV 예시를 사용해 주세요.')
    require('\0' not in text,'CSV에 사용할 수 없는 문자가 있습니다.')
    return raw,text


def csv_rows(text):
    try:
        reader=csv.reader(io.StringIO(text,newline=''),strict=True)
        headers=next(reader,[]);canonical=[HEADERS.get(h.strip()) for h in headers]
        require(all(canonical) and len(set(canonical))==len(canonical) and NEEDED<=set(canonical),
                'CSV 열은 기관코드·고객번호·청구월·금액·납기일과 선택 메모를 사용해 주세요.')
        rows=[];previous=reader.line_num
        for fields in reader:
            start,end=previous+1,reader.line_num;previous=end
            if not fields:continue
            require(len(rows)<MAX_ROWS,'한 번에 청구서 30행까지 가져올 수 있습니다.')
            require(len(fields)==len(headers),'CSV의 열 개수를 확인해 주세요.')
            row={HEADERS[key.strip()]:value.strip() for key,value in zip(headers,fields)}
            row.update(sourceRow=len(rows)+1,sourceLineStart=start,sourceLineEnd=end)
            rows.append(row)
        require(rows,'가져올 청구서가 없습니다.')
        return rows
    except csv.Error:require(False,'CSV의 따옴표·구분자·줄바꿈 형식을 확인해 주세요.')


def compile_rows(bank,rows):
    connections=registry(bank)['items'];compiled=[];known=set();today=clock_date(bank)
    for raw in rows:
        code=raw['billerId'].upper();number=raw['customerNumber'].upper()
        require(code in BILLERS and re.fullmatch(r'[A-Z0-9-]{3,32}',number),'기관코드와 고객번호 형식을 확인해 주세요.')
        matches=[c for c in connections if c['status']=='연결 중' and c['billerId']==code and c['customerNumber']==number]
        require(len(matches)==1,'내가 연결한 기관·고객번호의 청구서만 가져올 수 있습니다.',404)
        connection=matches[0];start=month(bank,raw['billingMonth'])
        try:due=date.fromisoformat(raw['dueDate'])
        except ValueError:require(False,'CSV의 실제 존재하는 납기일을 확인해 주세요.')
        require(0<=(due-start).days<=62 and -365<=(due-today).days<=365,'납기일은 청구월 시작부터 62일 이내이며 모의 오늘 전후 365일 이내여야 합니다.')
        literal=str(raw['amount'])
        require(bool(re.fullmatch(r'(?:[1-9]\d*|[1-9]\d{0,2}(?:,\d{3})+)',literal)),'청구 금액은 양의 정수 원화로 입력해 주세요.')
        amount=int(literal.replace(',',''));require(amount<=100000000,'청구 금액은 가상 1억 원 이내입니다.')
        memo=raw.get('memo','');require(len(memo)<=240,'청구서 메모는 240자 이내입니다.')
        ref=reference(bank,connection,raw['billingMonth']);require(ref not in known,'한 파일에 같은 기관·고객번호·청구월이 중복되어 있습니다.');known.add(ref)
        source=account_view(bank,connection['accountId'])
        existing=bank.s.scalar(select(BillInvoice).where(BillInvoice.owner==bank.owner,BillInvoice.reference==ref))
        if existing:require(existing.amount==amount and existing.body['dueDate']==due.isoformat(),'이미 등록한 같은 청구월의 금액/납기일과 다릅니다. 기존 청구서를 덮어쓰지 않습니다.',409)
        automatic=bool(not existing and connection['automatic'] and amount<=connection['monthlyLimit'] and due>today)
        hold='이미 불러온 청구서 · 다시 예약하지 않음' if existing else '자동 납부 꺼짐' if not connection['automatic'] else '월 승인 한도 초과 · 수동 확인 필요' if amount>connection['monthlyLimit'] else '이미 도래한 납기일 · 수동 확인 필요' if due<=today else ''
        compiled.append({'reference':ref,'connectionId':connection['id'],'connectionRevision':connection['revision'],
            'billerId':code,'name':connection['alias'],'customerNumberMasked':'*'*max(4,len(number)-4)+number[-4:],
            'billingMonth':raw['billingMonth'],'amount':amount,'dueDate':due.isoformat(),'memo':memo,
            'accountId':connection['accountId'],'sourceAccount':source,'monthlyLimit':connection['monthlyLimit'],
            'plannedAutomatic':automatic,'autoPayHoldReason':hold,'existingId':existing.id if existing else None,
            **{k:raw[k] for k in ('sourceRow','sourceLineStart','sourceLineEnd') if k in raw}})
    return compiled


def prepare(bank,source,rows):
    compiled=compile_rows(bank,rows);old=bank.s.get(Meta,source_key(bank,source['sourceId']))
    require(old or source_count(bank)<MAX_SOURCES,'원본 청구서 보관 한도에 도달했습니다.',409)
    require(len(bank.rows(BillInvoice))+sum(not r['existingId'] for r in compiled)<=120,'시연 청구서 보관 한도 120건을 초과합니다.',409)
    return {'source':source,'bills':compiled,'newCount':sum(not r['existingId'] for r in compiled),
            'duplicateCount':sum(bool(r['existingId']) for r in compiled),'autoReservedCount':sum(r['plannedAutomatic'] for r in compiled),
            'total':sum(r['amount'] for r in compiled if not r['existingId']),'registryRevision':registry(bank)['revision'],
            'clockDate':clock_date(bank).isoformat(),'alreadyImported':bool(old),'notice':NOTICE,
            'sourceNotice':'원본 파일과 해시·행 번호를 보존합니다. 확정은 청구서 등록이며 지금 출금하지 않습니다. 켜 둔 자동 납부는 승인 한도 내의 새 청구서만 모의 납기일에 예약합니다.'}


def simulated_rows(bank,connection_ids,period):
    require(len(set(connection_ids))==len(connection_ids),'같은 기관 연결을 중복 선택할 수 없습니다.')
    start=month(bank,period);next_month=date.fromisoformat(occurrence_date(start.isoformat(),'month',1,1).isoformat())
    rows=[]
    for index,identifier in enumerate(connection_ids,1):
        c=find(bank,identifier);biller=BILLERS[c['billerId']]
        rows.append({'billerId':c['billerId'],'customerNumber':c['customerNumber'],'billingMonth':period,'amount':str(biller['exampleAmount']),
                     'dueDate':next_month.replace(day=biller['dueDay']).isoformat(),'memo':'가상 기관의 합성 고지서','sourceRow':index})
    return rows


def route(bank,path,data):
    if path=='bill-source-read':
        row=bank.s.get(Meta,source_key(bank,data['sourceId']));require(row,'이 고객의 청구서 원본을 찾을 수 없습니다.',404)
        require(row.body['owner']==bank.owner,'이 고객의 청구서 원본이 아닙니다.',404)
        return row.body
    if path=='bill-csv-template':
        active=[c['id'] for c in registry(bank)['items'] if c['status']=='연결 중'];require(active,'먼저 가상 납부 기관을 연결해 주세요.')
        rows=simulated_rows(bank,active,clock_date(bank).isoformat()[:7]);out=io.StringIO(newline='');writer=csv.writer(out,lineterminator='\r\n');writer.writerow(['기관코드','고객번호','청구월','금액','납기일','메모'])
        for r in rows:writer.writerow([r[k] for k in ('billerId','customerNumber','billingMonth','amount','dueDate','memo')])
        raw=out.getvalue().encode('utf-8-sig')
        return {'filename':'온결-내연결-가상청구서.csv','content':base64.b64encode(raw).decode(),'sha256':hashlib.sha256(raw).hexdigest(),'notice':'내 가상 연결을 사용해 만든 편집용 예시입니다. 실제 기관의 고지서가 아닙니다.'}
    if path=='bill-csv-preview':
        raw,text=decode(data);rows=csv_rows(text);filename=data['filename'];kind='csv'
    else:
        period=data.get('month') or clock_date(bank).isoformat()[:7];rows=simulated_rows(bank,data['connectionIds'],period)
        raw=json.dumps({'notice':'실제 조회가 아닌 가상 기관 합성 고지서','month':period,'rows':rows},ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
        filename='가상기관-고지서-'+period+'.json';kind='demo-provider'
    source={'sourceId':hashlib.sha256(raw).hexdigest(),'filename':filename,'kind':kind,'bytes':len(raw),'content':base64.b64encode(raw).decode()}
    return bank.preview(path,prepare(bank,source,rows))


def confirm(bank,path,data):
    source=data['source'];key=source_key(bank,source['sourceId']);existing_source=bank.s.get(Meta,key)
    if existing_source:
        receipt=existing_source.body['receipt']
        return {**receipt,'alreadyImported':True,'count':0,'created':[],'autoReserved':0,'duplicateIds':[r['id'] for r in receipt['rows']],'duplicateCount':len(receipt['rows'])}
    require(data['registryRevision']==registry(bank)['revision'] and data['clockDate']==clock_date(bank).isoformat(),
            '기관 연결 조건이나 모의 날짜가 바뀌었습니다. 청구서를 다시 확인해 주세요.',409)
    require(source_count(bank)<MAX_SOURCES,'원본 청구서 보관 한도에 도달했습니다.',409)
    planned=[]
    for b in data['bills']:
        c=find(bank,b['connectionId']);require(c['revision']==b['connectionRevision'],'자동 납부 동의가 바뀌었습니다. 다시 확인해 주세요.',409)
        account_owned(bank,b['accountId'])
        existing=bank.s.scalar(select(BillInvoice).where(BillInvoice.owner==bank.owner,BillInvoice.reference==b['reference']))
        if existing:require(existing.amount==b['amount'] and existing.body['dueDate']==b['dueDate'],'같은 청구월의 청구서가 변경되었습니다.',409)
        planned.append((b,c,existing))
    require(len(bank.rows(BillInvoice))+sum(not r for _,_,r in planned)<=120,'시연 청구서 보관 한도 120건을 초과합니다.',409)
    created=[];duplicates=[];rows=[];automatic_count=0;at=stamp()
    for b,c,existing in planned:
        if existing:duplicates.append(existing.id);rows.append({'id':existing.id,'reference':b['reference'],'created':False,'sourceRow':b.get('sourceRow')});continue
        automatic=b['plannedAutomatic'];consent={'connectionId':c['id'],'revision':c['revision'],'monthlyLimit':c['monthlyLimit'],'accountId':c['accountId'],'at':at} if automatic else None
        body={k:b[k] for k in ('name','dueDate','connectionId','billerId','customerNumberMasked','billingMonth','accountId','memo','autoPayHoldReason')}
        body.update(status='예약 중' if automatic else '미납',createdAt=at,origin=source['kind'],sourceId=source['sourceId'],sourceFilename=source['filename'],
                    sourceRow=b.get('sourceRow'),sourceLineStart=b.get('sourceLineStart'),sourceLineEnd=b.get('sourceLineEnd'),
                    scheduledDate=b['dueDate'] if automatic else None,reservationKind='automatic' if automatic else None,autoPayConsent=consent,
                    attempts=[{'date':data['clockDate'],'status':'자동 예약' if automatic else '청구서 등록','sourceId':source['sourceId']}])
        if automatic:body['reservedAt']=at;automatic_count+=1
        invoice=BillInvoice(id=uid(),owner=bank.owner,reference=b['reference'],amount=b['amount'],revision=1,body=body);bank.s.add(invoice)
        created.append(invoice.id);rows.append({'id':invoice.id,'reference':b['reference'],'created':True,'sourceRow':b.get('sourceRow')})
    receipt={'sourceId':source['sourceId'],'filename':source['filename'],'sourceKind':source['kind'],'count':len(created),'created':created,
             'duplicateIds':duplicates,'duplicateCount':len(duplicates),'autoReserved':automatic_count,'rows':rows,'at':at,'alreadyImported':False,
             'notice':'가상 청구서를 등록했습니다. 지금 출금하지 않았습니다. 자동 예약은 승인한 계좌·한도의 모의 납기일에만 한 번 시도합니다.'}
    bank.s.add(Meta(key=key,body={**source,'owner':bank.owner,'receipt':receipt,'at':at,'by':bank.user.id}))
    touch(bank);bank.notify(bank.owner,'가상 청구서 '+str(len(created))+'건 등록 · 자동 납부 예약 '+str(automatic_count)+'건 · 아직 출금하지 않음')
    return receipt
