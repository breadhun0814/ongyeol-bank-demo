import { createServer } from 'node:http';
import { DatabaseSync } from 'node:sqlite';
import { randomUUID } from 'node:crypto';
import { existsSync, readFileSync } from 'node:fs';

import { fileURLToPath } from 'node:url';
import { searchPolicies } from './policy.mjs';

const db = new DatabaseSync(process.env.BANK_DB || fileURLToPath(new URL('./bank.sqlite', import.meta.url)));
db.exec('CREATE TABLE IF NOT EXISTS demo (id INTEGER PRIMARY KEY, body TEXT NOT NULL)');
const seed = {
  balance: 3850000, transfers: [], notices: [], locked: false, delayed: false, messages: [], tickets: [], schedules: [], day:0,
  invoices: [{id:'INV-204', customer:'모아스튜디오', amount:750000, paid:0, due:'11.30'}],
  deposits: [{id:'D-101', amount:300000, invoice:'INV-204'},{id:'D-102', amount:450000, invoice:'INV-204'}],
  rule:false, settlements:[], version:1,
};
db.prepare('INSERT OR IGNORE INTO demo VALUES (1, ?)').run(JSON.stringify(seed));
const sessions = new Map();
const previews = new Map();
const roles = new Set(['personal','business','staff','admin']);
const read = () => JSON.parse(db.prepare('SELECT body FROM demo WHERE id=1').get().body);
function write(action) {
  db.exec('BEGIN IMMEDIATE');
  try {
    const state = read();
    const result = action(state);
    db.prepare('UPDATE demo SET body=? WHERE id=1').run(JSON.stringify(state));
    db.exec('COMMIT');
    return result;
  } catch (error) {
    db.exec('ROLLBACK');
    throw error;
  }
}
function assert(condition, message, status=400) {
  if (!condition) throw Object.assign(new Error(message), {status});
}
const stamp = () => new Date().toISOString();
const won = n => n.toLocaleString('ko-KR') + '원';
function message(state, text, extra={}) {
  const entry = {id:randomUUID(), at:stamp(), text, ...extra};
  state.messages.push(entry);
  return entry;
}
function roleMessage(state, role, entry) {
  const histories=state.roleMessages??={};
  const log=histories[role]??=[];
  log.push({id:randomUUID(),at:stamp(),...entry});
  if (log.length>200) log.splice(0,log.length-200);
}
function evidence(state, ids, scope) {
  return {scope, ids, version:state.version, at:stamp(), model:'합성 데모 · 규칙 기반'};
}
const staffEvidence = [
  {source:'합성 통화 전사', detail:'재생 위치 00:18 · 이체 확인증 문의'},
  {source:'가상 웹채팅 원문', detail:'발송 시각 미확인 · 이체가 출금되었는지 확인하고 싶습니다.'},
];
function view(state, role) {
  if (role === 'personal') return {balance:state.balance, transfers:state.transfers, notices:state.notices, locked:state.locked, messages:state.messages, schedules:state.schedules??[],day:state.day??0,tickets:state.tickets.map(({id,subject,status,reply})=>({id,subject,status,reply}))};
  const messages=state.roleMessages?.[role]??[];
  if (role === 'business') return {messages,invoices:state.invoices, deposits:state.deposits, settlements:state.settlements??[], rule:state.rule, version:state.version};
  const tickets=state.tickets.map(ticket=>{
    const transfer=state.transfers.find(item=>item.id===ticket.transferId);
    const policy=transfer && searchPolicies('이체 출금 수취',transfer.at).matches[0];
    const policyEvidence=policy?[{source:policy.title,detail:'v'+policy.version+' · '+policy.article+' · '+policy.text}]:[];
    return {...ticket,transfer,evidence:[...policyEvidence,...staffEvidence]};
  });
  return {messages,tickets,delayed:state.delayed,day:state.day??0};
}
function preview(token, kind, data) {
  const id = randomUUID();
  previews.set(id,{token,kind,data,expires:Date.now()+600000});
  return {id,...data};
}
function confirm(token, kind, id, action) {
  const saved = previews.get(id);
  assert(saved?.token === token && saved.kind === kind && saved.expires > Date.now(), '미리보기를 다시 생성해 주세요.',409);
  const result = saved.result ?? write(state=>action(state,saved.data));
  saved.result = result;
  return result;
}
const money = value => Number.isSafeInteger(value) && value > 0 && value <= 100000000;
const clean = (value, max=240) => typeof value === 'string' ? value.trim().slice(0,max) : '';
function transferPreview(state, token, input) {
  const recipient=clean(input.recipient,40);
  assert(money(input.amount) && input.amount<=state.balance && recipient,
    '받는 분과 금액을 확인해 주세요. 가상 잔액은 '+won(state.balance)+'입니다.');
  return preview(token,'transfer-preview',{amount:input.amount,recipient,balance:state.balance});
}
function executeTransfer(state, data) {
  state.balance-=data.amount;
  const entry={id:randomUUID(), amount:data.amount,recipient:data.recipient,at:stamp(),status:'처리 완료',recipientStatus:'미확인'};
  state.transfers.unshift(entry);
  state.notices.unshift(data.recipient+'님에게 '+won(data.amount)+' 이체 완료');
  state.version++;
  return entry;
}
const seoulMonth = new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Seoul',year:'numeric',month:'2-digit'});
function transferSearch(state, text) {
  const previous=state.messages.findLast(item=>item.type==='transfer-search')?.filters;
  const continuation=/^(그중|그대로|받는 분|금액)/.test(text);
  if (continuation && !previous) return message(state,'먼저 이체 내역을 조회해 주세요.');
  const filters=continuation?{...previous}:{month:null,recipient:null,min:null};
  if (/이번\s*달/.test(text)) filters.month=seoulMonth.format(new Date());
  if (/전체\s*기간/.test(text)) filters.month=null;
  const recipient=text.match(/받는 분\s+([가-힣]{2,8}?)\s*(?:만)?$/u);
  const min=text.match(/(?:금액\s+)?([1-9]\d*|[1-9]\d{0,2}(?:,\d{3})+)원\s*이상/u);
  if (/받는 분/.test(text) && !recipient) return message(state,'받는 분 이름을 지정해 주세요. 예를 들어 “받는 분 홍길동만”으로 조회할 수 있습니다.');
  if (/금액|이상|이하|미만/.test(text) && (!min || /이하|미만/.test(text))) return message(state,'“금액 10,000원 이상” 형식으로 최소 금액을 지정해 주세요.');
  if (recipient) filters.recipient=recipient[1];
  if (min) {
    filters.min=Number(min[1].replaceAll(',',''));
    if (!money(filters.min)) return message(state,'조회 금액을 1원 이상 1억원 이하로 입력해 주세요.');
  }
  const matches=state.transfers.filter(item=>
    (!filters.month || seoulMonth.format(new Date(item.at))===filters.month) &&
    (!filters.recipient || item.recipient===filters.recipient) &&
    (!filters.min || item.amount>=filters.min));
  const items=matches.slice(0,10).map(({id,recipient,amount})=>({id,recipient,amount}));
  const scope=['입출금계좌',filters.month??'전체 기간',filters.recipient?'받는 분 '+filters.recipient:'모든 수취인',filters.min?won(filters.min)+' 이상':'모든 금액'].join(' · ');
  return message(state,'이체 내역 '+matches.length+'건'+(matches.length>items.length?' · 최근 10건 표시':''),{
    type:'transfer-search',filters,items,evidence:evidence(state,items.map(item=>item.id),scope),
  });
}
function route(path, role, token, input, fromChat=false) {
  const state = read();
  if (path === 'state') return view(state,role);
  if (role === 'personal') {
    switch (path) {
      case 'transfer-preview':
        return transferPreview(state,token,input);
      case 'transfer-confirm':
        return confirm(token,'transfer-preview',input.id,(s,data)=>{
          assert(s.balance===data.balance,'잔액이 바뀌었습니다. 다시 미리보기를 생성해 주세요.',409);
          const entry=executeTransfer(s,data);
          if (data.fromChat) message(s,'가상 이체가 처리되었습니다. 수취 확인은 미확인입니다.',{
            transferId:entry.id,evidence:evidence(s,[entry.id],'입출금계좌 · 가상 이체'),
          });
          return entry;
        });
      case 'schedule-preview': {
        const recipient=clean(input.recipient,40);
        assert(money(input.amount) && recipient && Number.isInteger(input.days) && input.days>=1 && input.days<=365,'받는 분, 금액, 예약일을 확인해 주세요.');
        return preview(token,path,{recipient,amount:input.amount,day:(state.day??0)+input.days});
      }
      case 'schedule-confirm':
        return confirm(token,'schedule-preview',input.id,(s,data)=>{
          assert(data.day>(s.day??0),'예약일이 지났습니다. 다시 미리보기를 생성해 주세요.',409);
          const entry={...data,id:randomUUID(),status:'예약 중'};
          (s.schedules??=[]).push(entry);
          return entry;
        });
      case 'cancel-preview': {
        const entry=state.schedules?.find(item=>item.id===input.scheduleId && item.status==='예약 중');
        assert(entry,'취소할 예약을 찾을 수 없습니다.',409);
        return preview(token,path,{scheduleId:entry.id,recipient:entry.recipient,amount:entry.amount});
      }
      case 'cancel-confirm':
        return confirm(token,'cancel-preview',input.id,(s,data)=>{
          const entry=s.schedules?.find(item=>item.id===data.scheduleId && item.status==='예약 중');
          assert(entry,'예약이 이미 처리되었습니다.',409);
          entry.status='취소 완료';
          return entry;
        });
      case 'card-preview': return preview(token,path,{locked:!state.locked});
      case 'card-confirm': return confirm(token,'card-preview',input.id,(s,data)=>{
        assert(s.locked!==data.locked,'카드 상태가 바뀌었습니다. 다시 미리보기를 생성해 주세요.',409);
        s.locked=data.locked;
        return data;
      });
      case 'chat':
        return write(s=>{
          const text=clean(input.text,500);
          assert(text,'메시지를 입력해 주세요.');
          message(s,text,{user:true});
          if (/^잔액증명서(?:\s*발급)?$/u.test(text)) {
            const statement=route('statement',role,token,{kind:'balance'});
            return message(s,'발급 시점의 가상 원화 잔액은 '+won(statement.balance)+'입니다.',{
              statement,evidence:evidence(s,['DEMO-CHECKING'],'온결 입출금 · 발급 시점 잔액'),
            });
          }
          if (/약관|조항|규정/.test(text)) {
            const start=performance.now();
            const transfer=s.transfers.find(item=>item.id===input.selected);
            const query=transfer && !/이체|송금|예약|카드/.test(text)?'이체 '+text:text;
            const result=searchPolicies(query,transfer?.at??stamp());
            const [best]=result.matches;
            const trace={
              tool:'가상 약관 키워드 검색',intent:'문서 근거 조회',asOf:result.asOf,
              count:result.matches.length,elapsedMs:Math.round((performance.now()-start)*100)/100,
            };
            return message(s,best?.text??'관련 약관을 찾지 못했습니다. 이체, 예약 이체, 카드 중 어떤 업무인지 알려 주세요.',{
              evidence:{
                ...evidence(s,result.matches.map(doc=>doc.id),transfer?'선택 이체의 거래일 기준':'조회일 기준 고객용 가상 문서'),
                documents:result.matches,trace,
              },
            });
          }
          if (/월세|지연 거래/.test(text)) {
            const ids=s.delayed?['RENT-1103']:[];
            return message(s,s.delayed?'지난달 월세 출금 1건 · '+won(650000):'지난달 월세 조회 결과 0건입니다. 지연 거래가 반영될 수 있습니다.',{type:'rent',evidence:evidence(s,ids,'입출금계좌 · 지난달 · 월세')});
          }
          if (/확인증/.test(text)) {
            const ordinal=text.match(/(?:([1-9]\d*)|([첫두세네]))\s*번째/u);
            const prior=s.messages.findLast(item=>item.type==='transfer-search');
            const index=ordinal && (ordinal[1]?Number(ordinal[1]):'첫두세네'.indexOf(ordinal[2])+1);
            const id=ordinal?prior?.items[index-1]?.id:input.selected;
            if (/번째|그중/.test(text) && (!ordinal || !id)) return message(s,'직전 이체 조회 결과에서 발급할 번호를 알려 주세요.');
            const transfer=id?s.transfers.find(t=>t.id===id):s.transfers[0];
            if (transfer) return message(s,transfer.recipient+'님 이체 '+won(transfer.amount)+' · 은행 처리 완료 · 수취 확인 미확인',{transferId:transfer.id,evidence:evidence(s,[transfer.id],'입출금계좌 · 선택 거래')});
            return message(s,'확인증을 발급할 이체가 없습니다.');
          }
          if (/이체\s*내역|^(그중|그대로|받는 분|금액)/.test(text)) return transferSearch(s,text);
          if (/이체/.test(text)) {
            const fields=text.match(/^([가-힣]{2,8})에게\s+([1-9]\d*|[1-9]\d{0,2}(?:,\d{3})+)원\s+이체(?:해\s*줘)?[.!]?$/u);
            if (!fields) return message(s,'받는 분과 원화 금액을 알려 주세요. 예를 들어 “홍길동에게 50,000원 이체해 줘”라고 입력할 수 있습니다.');
            const amount=Number(fields[2].replaceAll(',',''));
            if (!money(amount) || amount>s.balance) return message(s,'이체 가능 금액을 확인해 주세요. 가상 잔액은 '+won(s.balance)+'입니다.',{evidence:evidence(s,[],'입출금계좌 · 이체 가능 금액')});
            const proposal=preview(token,'transfer-preview',{recipient:fields[1],amount,balance:s.balance,fromChat:true});
            return message(s,'받는 분과 금액을 확인해 주세요.',{proposal});
          }
          return message(s,'“지난달 월세 찾아줘” 또는 “이체확인증 발급”으로 조회할 수 있습니다.',{status:'미조회'});
        });
      case 'ticket':
        return write(s=>{
          const subject=clean(input.subject);
          assert(subject && s.transfers.some(t=>t.id===input.transferId),'문의 내용과 공유할 거래를 확인해 주세요.');
          const id=randomUUID();
          s.tickets.push({id,subject,transferId:input.transferId,status:'접수',at:stamp()});
          message(s,'거래 문의가 접수되었습니다.',{ticketId:id});
          return {id};
        });
      case 'receipt': {
        const t=state.transfers.find(t=>t.id===input.id);
        assert(t,'거래를 찾을 수 없습니다.',404);
        return t;
      }
      case 'statement': {
        assert(input.kind==='balance' || input.kind==='transactions','발급할 서류를 선택해 주세요.');
        const issuedAt=stamp();
        const document={kind:input.kind,issuedAt,account:'온결 입출금',currency:'KRW',version:state.version};
        if (input.kind==='balance') return {...document,balance:state.balance};
        const month=input.month;
        assert(typeof month==='string' && (month==='' || /^\d{4}-(0[1-9]|1[0-2])$/.test(month)),'조회 월을 확인해 주세요.');
        const transfers=state.transfers.filter(item=>!month || seoulMonth.format(new Date(item.at))===month);
        return {...document,month,transfers,total:transfers.reduce((sum,item)=>sum+item.amount,0)};
      }
    }
  }
  if (role==='staff' || role==='admin') {
    if (path==='chat') {
      const text=clean(input.text,500);
      assert(text,'메시지를 입력해 주세요.');
      if (role==='admin' && /지연|모의 시계/.test(text)) return {
        text:'모의 '+(state.day??0)+'일차 · 지연 월세 데이터 '+(state.delayed?'반영 완료':'반영 대기'),
        evidence:evidence(state,state.delayed?['RENT-1103']:[],'관리자 시연 데이터'),
      };
      if (/문의|접수|답변/.test(text)) {
        const open=state.tickets.filter(ticket=>ticket.status==='접수');
        return {text:'답변 대기 문의 '+open.length+'건 · 고객 문의 검토 화면에서 근거를 확인할 수 있습니다.',
          evidence:evidence(state,open.map(ticket=>ticket.id),'직원 문의 검토 · 접수 상태')};
      }
      return {text:role==='admin'?'“지연 거래 상태”, “모의 시계”, “접수 문의”를 조회할 수 있습니다.':'“접수 문의”로 답변 대기 건을 조회할 수 있습니다.'};
    }
    if (path==='clock' && role==='admin') return write(s=>{
      assert(Number.isInteger(input.days) && input.days>=1 && input.days<=365,'1~365일을 입력해 주세요.');
      s.day=(s.day??0)+input.days;
      const due=(s.schedules??[]).filter(entry=>entry.status==='예약 중' && entry.day<=s.day).sort((a,b)=>a.day-b.day);
      for (const entry of due) {
        if (s.balance>=entry.amount) {
          entry.transferId=executeTransfer(s,entry).id;
          entry.status='처리 완료';
        } else {
          entry.status='실패 · 잔액 부족';
          s.notices.unshift(entry.recipient+'님 예약 이체 실패 · 잔액 부족');
        }
      }
      return {day:s.day};
    });
    if (path==='reply') return write(s=>{
      const ticket=s.tickets.find(t=>t.id===input.id);
      const reply=clean(input.reply,1000);
      assert(ticket?.status==='접수' && reply,'접수된 문의와 답변을 확인해 주세요.');
      Object.assign(ticket,{status:'답변 완료',reply});
      const transfer=s.transfers.find(item=>item.id===ticket.transferId);
      const policy=transfer && searchPolicies('이체 출금 수취',transfer.at).matches[0];
      const documents=policy?[policy]:[];
      const ids=[ticket.transferId,...documents.map(doc=>doc.id)];
      return message(s,reply,{ticketId:ticket.id,type:'reply',evidence:{
        ...evidence(s,ids,'직원 검토 · 선택 이체의 거래일 기준'),documents,
      }});
    });
    if (path==='delay' && role==='admin') return write(s=>{
      assert(!s.delayed,'이미 반영되었습니다.',409);
      s.delayed=true;
      s.version++;
      const affected=s.messages.filter(m=>m.type==='rent' && !m.evidence.ids.length);
      for (const prior of affected) message(s,'지연 거래 반영으로 정정합니다. 지난달 월세 출금 1건 · '+won(650000),{type:'correction',prior:prior.id,evidence:evidence(s,['RENT-1103'],'입출금계좌 · 지난달 · 월세')});
      return {corrected:affected.length};
    });
  }
  if (role==='business') {
    if (path==='chat') {
      const text=clean(input.text,500);
      assert(text,'메시지를 입력해 주세요.');
      if (/정산\s*미리보기/.test(text)) {
        const ids=text.toUpperCase().match(/\bD-\d+\b/g);
        if (!ids?.length) return {text:'미리볼 입금 ID를 알려 주세요. 예를 들어 “D-101 D-102 정산 미리보기”라고 입력하세요.'};
        const proposal=route('match-preview',role,token,{ids},true);
        return {text:'입금과 정산 후 미수금을 확인해 주세요.',proposal};
      }
      if (/미처리|입금 목록/.test(text)) {
        const amount=text.match(/(\d{1,3}(?:,\d{3})+|\d+)\s*(만)?\s*원\s*이상/u);
        const min=amount?Number(amount[1].replaceAll(',',''))*(amount[2]?10000:1):0;
        if ((/금액|이상|이하|미만|초과/.test(text) && !amount) || (amount && !money(min))) return {text:'예를 들어 “미처리 중 10만 원 이상”으로 최소 금액을 지정해 주세요.'};
        const deposits=state.deposits.filter(d=>!d.matched && d.amount>=min);
        return {text:'미처리 입금 '+deposits.length+'건',deposits,
          evidence:evidence(state,deposits.map(d=>d.id),'기업 미처리 입금'+(min?' · '+won(min)+' 이상':''))};
      }
      if (/미수금|자금 일정/.test(text)) {
        const invoice=state.invoices[0];
        return {text:invoice.id+' · 미수금 '+won(invoice.amount-invoice.paid)+' · 입금 예정일 '+invoice.due,
          evidence:evidence(state,[invoice.id],'기업 미수금과 자금 일정')};
      }
      return {text:'“미처리 중 10만 원 이상”, “D-101 D-102 정산 미리보기”, “미수금”을 요청할 수 있습니다.'};
    }
    if (path==='rule-test') {
      const request=clean(input.text);
      assert(/청구서 번호/.test(request) && /합계/.test(request) && !/제외|빼고|또는|상관없이/.test(request),'시연에서는 청구서 번호와 입금 합계가 모두 일치하는 규칙을 시험할 수 있습니다.');
      return preview(token,path,{condition:'메일 청구서 번호와 입금 합계 일치',counterexample:'과거 합성 거래 D-088 · 메일 청구서 번호 누락 · 기존 담당자는 계약서와 대조하여 확정',candidate:'D-101 + D-102 → INV-204 · 메일 번호와 합계 일치'});
    }
    if (path==='rule-approve') return confirm(token,'rule-test',input.id,s=>{s.rule=true;return {approved:true};});
    if (path==='match-preview') {
      const invoice=state.invoices[0];
      assert(Array.isArray(input.ids) && input.ids.length>0,'입금 항목을 선택해 주세요.');
      const ids=new Set(input.ids);
      const deposits=state.deposits.filter(d=>!d.matched && d.invoice===invoice.id && ids.has(d.id));
      assert(deposits.length===ids.size,'선택한 입금 중 정산할 수 없는 항목이 있습니다. 새로고침 후 다시 선택해 주세요.',409);
      const total=deposits.reduce((sum,d)=>sum+d.amount,0);
      assert(total>0 && total<=invoice.amount-invoice.paid,'입금 선택이나 미수금을 확인해 주세요.');
      return preview(token,path,{ids:deposits.map(d=>d.id),total,paid:invoice.paid,remaining:invoice.amount-invoice.paid-total,due:invoice.due,version:state.version,fromChat});
    }
    if (path==='match-confirm') return confirm(token,'match-preview',input.id,(s,data)=>{
      const invoice=s.invoices[0];
      const selected=s.deposits.filter(d=>data.ids.includes(d.id));
      assert(invoice.paid===data.paid && selected.length===data.ids.length && selected.every(d=>!d.matched && d.invoice===invoice.id) &&
        selected.reduce((sum,d)=>sum+d.amount,0)===data.total,'정산 상태가 바뀌었습니다. 다시 미리보기를 생성해 주세요.',409);
      const included=selected.map(({id,amount})=>({id,amount}));
      const excluded=s.deposits.filter(d=>!data.ids.includes(d.id)).map(d=>({
        id:d.id,amount:d.amount,reason:d.matched?'이미 확정된 입금':d.invoice!==invoice.id?'다른 청구서 대상':'이번 정산에서 선택되지 않음',
      }));
      invoice.paid+=data.total;
      for (const deposit of selected) deposit.matched=invoice.id;
      s.version++;
      const settlement={id:randomUUID(),at:stamp(),invoiceId:invoice.id,customer:invoice.customer,
        invoiceAmount:invoice.amount,previousDue:invoice.amount-data.paid,remaining:invoice.amount-invoice.paid,
        total:data.total,due:invoice.due,included,excluded};
      (s.settlements??=[]).unshift(settlement);
      if (data.fromChat) roleMessage(s,'business',{text:'정산을 확정했습니다. 확정 기록에서 보고서를 열 수 있습니다.'});
      return data;
    });
  }
  assert(false,'이 역할에서 접근할 수 없는 업무입니다.',403);
}
const assets = new Map([['/',['index.html','text/html']],['/app.js',['app.js','text/javascript']],['/style.css',['style.css','text/css']]]);
if (existsSync(new URL('./dist/web.html',import.meta.url))) assets.set('/',['dist/web.html','text/html']);
export async function handleRequest(req,res) {
  try {
    const bundle=req.url?.match(/^\/assets\/([a-zA-Z0-9_-]+\.(js|css))$/);
    if ((assets.has(req.url) || bundle) && req.method==='GET') {
      const [file,type]=assets.get(req.url) ?? ['dist/assets/'+bundle[1],bundle[2]==='js'?'text/javascript':'text/css'];
      assert(existsSync(new URL('./'+file,import.meta.url)),'파일을 찾을 수 없습니다.',404);
      res.writeHead(200,{'Content-Type':type+'; charset=utf-8'});
      return res.end(readFileSync(new URL('./'+file, import.meta.url)));
    }
    assert(req.method==='POST' && req.url?.startsWith('/api/'),'경로를 찾을 수 없습니다.',404);
    let body='';
    for await (const chunk of req) {
      body+=chunk;
      assert(body.length<16000,'요청이 너무 큽니다.',413);
    }
    let input;
    try { input=JSON.parse(body||'{}'); } catch { assert(false,'JSON 요청을 확인해 주세요.'); }
    assert(input && typeof input==='object','요청을 확인해 주세요.');
    const path=req.url.slice(5);
    const token=req.headers.authorization?.replace(/^Bearer /,'');
    let result;
    if (path==='login') {
      assert(roles.has(input.role) && input.password==='demo-bank','시연 계정을 확인해 주세요.',401);
      result={token:randomUUID()};
      sessions.set(result.token,input.role);
    } else {
      const role=sessions.get(token);
      assert(role,'시연 계정으로 로그인해 주세요.',401);
      result=route(path,role,token,input);
      if (path==='chat' && role!=='personal') {
        const {proposal,...response}=result;
        write(s=>{
          roleMessage(s,role,{text:clean(input.text,500),user:true});
          roleMessage(s,role,response);
        });
      }
    }
    res.writeHead(200,{'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store'});
    res.end(JSON.stringify(result));
  } catch (error) {
    if (!error.status) console.error(error);
    res.writeHead(error.status||500,{'Content-Type':'application/json; charset=utf-8'});
    res.end(JSON.stringify({error:error.status?error.message:'처리 중 오류가 발생했습니다. 다시 시도해 주세요.'}));
  }
}
if (process.env.BANK_IN_PROCESS !== '1') {
  const port=Number(process.env.PORT || 4173);
  createServer(handleRequest).listen(port,'127.0.0.1',()=>console.log('은행 데모 http://127.0.0.1:'+port));
}
