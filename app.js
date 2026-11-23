const main = document.querySelector('#main');
const chat = document.querySelector('#chat');
const nav = document.querySelector('#nav');
const rolePicker = document.querySelector('#role');
const notice = document.querySelector('#notice');
let token, state, pending, selected, rule, receipt, lastRetry, statement;
let page = '홈';
let role = 'personal';
let chatOpen = true;
let busy = false;
const won = value => Number(value).toLocaleString('ko-KR') + '원';
const esc = value => String(value ?? '').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const date = value => new Intl.DateTimeFormat('ko-KR',{timeZone:'Asia/Seoul',dateStyle:'medium',timeStyle:'short'}).format(new Date(value));
const btn = (label,action,primary=false) => `<button type="button" data-action="${action}" class="${primary?'primary':''}">${label}</button>`;
const heading = title => `<h1>${title}</h1>`;
const panel = (title,body) => `<section><h2>${title}</h2>${body}</section>`;
const row = (a,b) => `<div class="row"><span>${a}</span><strong>${b}</strong></div>`;
async function api(name, input={}) {
  const response = await fetch('/api/'+name,{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+token},body:JSON.stringify(input)});
  const result = await response.json();
  if (!response.ok) throw new Error(result.error);
  return result;
}
async function refresh() {
  state = await api('state');
  render();
}
async function run(action) {
  if (busy) return;
  busy=true;
  notice.textContent='처리 중…';
  try {
    await action();
    notice.textContent='';
    lastRetry=undefined;
  } catch(error) {
    lastRetry=action;
    notice.replaceChildren(document.createTextNode(error.message+' '));
    notice.insertAdjacentHTML('beforeend',btn('다시 시도','retry'));
  } finally { busy=false; }
}
async function login(nextRole) {
  const session=await api('login',{role:nextRole,password:'demo-bank'});
  token=session.token;
  role=nextRole;
  page='홈';
  pending=selected=rule=receipt=statement=undefined;
  await refresh();
}
function transactions() {
  return state.transfers.length?state.transfers.map(t=>row(esc(t.recipient)+' · '+date(t.at),won(t.amount)+' '+btn('거래 선택','select:'+t.id))).join(''):'<p class="muted">최근 가상 이체가 없습니다.</p>';
}
function details(evidence) {
  if (!evidence) return '';
  const sources=(evidence.documents??[]).map(doc=>
    `<p><strong>${esc(doc.title)} · ${esc(doc.article)} · v${esc(doc.version)}</strong><br>적용 시작일 ${esc(doc.effective)}<br>${esc(doc.text)}</p>`).join('');
  const trace=evidence.trace;
  const traceHtml=trace?`<p>${esc(trace.intent)} · ${esc(trace.tool)}<br>적용 기준일 ${esc(trace.asOf)} · 결과 ${esc(trace.count)}건 · ${esc(trace.elapsedMs)}ms</p>`:'';
  return `<details><summary>조회 범위·근거 보기</summary><p>${esc(evidence.scope)}</p><p>${date(evidence.at)} · 데이터 v${evidence.version}</p><p>근거 ID ${evidence.ids.map(esc).join(', ') || '조회 결과 0건'}</p>${sources}${traceHtml}<small>${esc(evidence.model)}</small></details>`;
}
function messages() {
  const log=state.messages;
  return log.map(m=>{
    const prior=log.find(p=>p.id===m.prior);
    const items=m.items?.length?`<ol>${m.items.map(item=>`<li>${esc(item.recipient)} · ${won(item.amount)} ${btn('이 거래 선택','select:'+item.id)}</li>`).join('')}</ol>`:'';
    const deposits=m.deposits?.length?`<ul>${m.deposits.map(item=>`<li>${esc(item.id)} · ${won(item.amount)}</li>`).join('')}</ul>`:'';
    const document=m.statement?btn('발급한 잔액증명서 열기','chat-statement:'+m.id):'';
    return `<div class="bubble ${m.user?'mine':''} ${prior?'correction':''}"><p>${esc(m.text)}</p>${items}${deposits}${details(m.evidence)}${document}${prior?`<details><summary>이전 답변</summary><p>${esc(prior.text)}</p></details>`:''}${m.transferId?`<div class="buttons">${btn('이체확인증','receipt:'+m.transferId)} ${btn('이 거래에 문의','inquire:'+m.transferId)}</div>`:''}</div>`;
  }).join('');
}
function chatTransfer() {
  if (pending?.type==='chat-match') return panel('채팅 정산 미리보기',
    row('포함 입금',pending.ids.map(esc).join(' + '))+row('정산 금액',won(pending.total))+
    row('확정 후 미수금',won(pending.remaining))+row('입금 예정일',esc(pending.due))+
    '<div class="buttons">'+btn('채팅 정산 확정','match-confirm',true)+btn('미리보기 닫기','dismiss-preview')+'</div>');
  if (pending?.type!=='chat-transfer') return '';
  return panel('채팅 이체 미리보기',
    row('받는 분',esc(pending.recipient))+row('이체 금액',won(pending.amount))+
    row('이체 후 잔액',won(pending.balance-pending.amount))+
    '<div class="buttons">'+btn('채팅 이체 확정','transfer-confirm',true)+btn('미리보기 닫기','dismiss-preview')+'</div>');
}
function schedules() {
  return panel('예약 이체 · 모의 '+state.day+'일차',
    '<form data-form="schedule"><label>예약 받는 분<input name="recipient" required maxlength="40"></label><label>예약 금액 (원)<input name="amount" type="number" required min="1"></label><label>며칠 후 실행<input name="days" type="number" required min="1" max="365" value="1"></label><button>예약 이체 미리보기</button></form>'+
    (pending?.type==='schedule'?row(esc(pending.recipient)+' · 모의 '+pending.day+'일차',won(pending.amount))+btn('예약 확정','schedule-confirm',true):'')+
    (pending?.type==='cancel'?row(esc(pending.recipient),won(pending.amount))+btn('예약 취소 확정','cancel-confirm',true):'')+
    (state.schedules.length?state.schedules.map(item=>row(esc(item.recipient)+' · '+won(item.amount)+' · '+item.day+'일차',esc(item.status)+(item.status==='예약 중'?' '+btn('예약 취소','cancel-preview:'+item.id):''))).join(''):'<p class="muted">예약 내역이 없습니다.</p>'));
}
function personal() {
  if (page==='계좌') return heading('내 계좌')+panel('온결 입출금',row('가상 원화 잔액',won(state.balance)))+panel('거래내역',transactions())+
    panel('서류 발급',btn('잔액증명서 발급','balance-statement')+
      '<form data-form="statement"><label>거래내역서 조회 월 (선택)<input type="month" name="month"></label><button>이체 거래내역서 발급</button></form>');
  if (page==='계좌 서류' && statement) {
    const balance=statement.kind==='balance';
    const body=balance?row('발급 시점 잔액',won(statement.balance)):
      row('조회 기간',esc(statement.month||'전체 기간'))+row('이체 건수',statement.transfers.length+'건')+row('이체 합계',won(statement.total))+
      statement.transfers.map(item=>row(date(item.at)+' · '+esc(item.recipient),won(item.amount))).join('');
    return `<section class="receipt"><h1>${balance?'가상 잔액증명서':'가상 이체 거래내역서'}</h1><p>시연용 · 온결은행</p>
      ${row('계좌',esc(statement.account))}${row('발급 일시',date(statement.issuedAt))}${row('원장 버전','v'+esc(statement.version))}${body}
      <div class="buttons">${btn('계좌로 돌아가기','page:계좌')}${btn('인쇄·PDF 저장','print')}</div></section>`;
  }
  if (page==='이체') return heading('가상 이체')+panel('즉시 이체',`<form data-form="transfer"><label>받는 분<input name="recipient" required maxlength="40" placeholder="예시 홍길동"></label><label>금액 (원)<input name="amount" type="number" required min="1" step="1" placeholder="50000"></label><button class="primary">이체 미리보기</button></form>`)+(pending?.type==='transfer'?panel('이체 내용을 확인해 주세요',row(esc(pending.recipient),won(pending.amount))+row('이체 후 잔액',won(pending.balance-pending.amount))+btn('가상 이체 확정','transfer-confirm',true)):'')+schedules();
  if (page==='카드') return heading('카드')+panel('온결 체크',row('카드 상태',state.locked?'잠금':'이용 가능')+btn(state.locked?'잠금 해제 미리보기':'잠금 미리보기','card-preview')+(pending?.type==='card'?'<p>변경 후 '+(pending.locked?'잠금':'이용 가능')+'</p>'+btn('카드 상태 변경 확정','card-confirm',true):''));
  if (page==='전체') return heading('전체 메뉴')+panel('시연 업무',`<div class="buttons">${btn('알림함','page:알림함')}${btn('고객 문의','page:고객 문의')}${btn('AI 작동 방식','page:AI 작동 방식')}</div>`)+panel('준비 중','예·적금, 외환, 반복 이체, 금융 생활 분석');
  if (page==='알림함') return heading('알림함')+panel('이체 알림',state.notices.length?state.notices.map(n=>`<p>${esc(n)}</p>`).join(''):'알림이 없습니다.');
  if (page==='고객 문의') return heading('고객 문의')+panel('접수 내역',state.tickets.length?state.tickets.map(t=>row(esc(t.subject),esc(t.status))).join(''):'접수된 문의가 없습니다.');
  if (page==='AI 작동 방식') return heading('AI 작동 방식')+panel('관찰 가능한 조회 기록',state.messages.filter(m=>m.evidence).map(m=>details(m.evidence)).join('')||'아직 조회 기록이 없습니다.')+panel('평가','학습 및 모델 비교 평가 미실행');
  if (page==='확인증' && receipt) return `<section class="receipt"><h1>가상 이체확인증</h1><p>시연용 · 온결은행</p>${row('받는 분',esc(receipt.recipient))}${row('가상 이체 금액',won(receipt.amount))}${row('이체 일시',date(receipt.at))}${row('은행 처리 상태',esc(receipt.status))}${row('수취인 확인',esc(receipt.recipientStatus))}<p>거래 ID ${esc(receipt.id)}</p>${btn('인쇄·PDF 저장','print')}</section>`;
  return heading('나의 금융')+`<section class="hero"><small>온결 입출금 · 원화 잔액</small><strong>${won(state.balance)}</strong>${btn('가상 이체','page:이체')}</section>`+panel('최근 거래',transactions())+panel('최근 알림',esc(state.notices[0]||'새로운 알림이 없습니다.'));
}
function business() {
  const report=state.settlements?.find(entry=>entry.id===page);
  if (report) {
    const list=items=>items.length?items.map(item=>row(esc(item.id)+(item.reason?' · '+esc(item.reason):''),won(item.amount))).join(''):'<p>입금 없음</p>';
    return `<section class="receipt"><h1>가상 정산 보고서</h1><p>시연용 · 온결은행 · ${date(report.at)}</p><p>정산 ID ${esc(report.id)}</p>
      ${row('청구서 '+esc(report.invoiceId)+' · '+esc(report.customer),won(report.invoiceAmount))}
      ${row('확정 전 미수금',won(report.previousDue))}${row('이번 정산 금액',won(report.total))}
      ${row('확정 후 미수금',won(report.remaining))}${row('입금 예정일',esc(report.due))}
      <h2>포함 입금</h2>${list(report.included)}<h2>제외 입금</h2>${list(report.excluded)}
      <div class="buttons">${btn('정산 목록','page:홈')}${btn('인쇄·PDF 저장','print')}</div></section>`;
  }
  const invoice=state.invoices[0];
  return heading('기업 입금 대조')+panel('미수금과 자금 일정',row(invoice.customer+' · '+invoice.id,won(invoice.amount-invoice.paid))+row('입금 예정일 '+invoice.due,invoice.paid===invoice.amount?'정산 완료':'입금 확인 필요'))+
    panel('입금 목록',`<form data-form="match">${state.deposits.map(d=>`<label class="row"><span><input type="checkbox" name="ids" value="${d.id}" ${d.matched?'disabled':''}> ${d.id} · ${won(d.amount)}</span><span>${d.matched?'확정 완료':state.rule?'규칙 후보':'미처리'}</span></label>`).join('')}<button class="primary">선택 입금 미리보기</button></form>`)+
    (pending?.type==='match'?panel('정산 영향',row(pending.ids.join(' + '),won(pending.total))+row('확정 후 미수금',won(pending.remaining))+row('자금 일정 '+pending.due,pending.remaining?'잔여 입금 예정':'이 일정 정산 완료')+btn('담당자 정산 확정','match-confirm',true)):'')+
    panel('확정 기록',state.settlements?.length?state.settlements.map(entry=>row(esc(entry.invoiceId)+' · '+date(entry.at),won(entry.total)+' '+btn('정산 보고서 보기','page:'+entry.id))).join(''):'<p>확정 기록이 없습니다.</p>')+
    panel('정산 규칙',`<form data-form="rule"><label>시험할 요청<input required name="text" value="메일 청구서 번호와 입금 합계가 맞을 때만 후보로 올려줘"></label><button>합성 사례로 규칙 시험</button></form>${rule?`<p>${esc(rule.condition)}</p><p>${esc(rule.candidate)}</p><p><strong>과거 반례</strong> ${esc(rule.counterexample)}</p>${btn('이 규칙 승인','rule-approve',true)}`:''}`);
}
function staff() {
  return heading(role==='admin'?'시연 데이터 관리':'고객 문의 검토')+(role==='admin'?panel('지연 거래',state.delayed?'<p>가상 월세 거래가 반영되었습니다.</p>':btn('지연 월세 거래 반영','delay',true))+panel('예약 이체 모의 시계',`<p>모의 ${state.day}일차</p><form data-form="clock"><label>진행할 일수<input name="days" type="number" required min="1" max="365" value="1"></label><button>모의 시계 진행</button></form>`):'')+
    (state.tickets.length?state.tickets.map(t=>panel(esc(t.subject),row('문의 상태',esc(t.status))+(t.transfer?row('이체 '+esc(t.transfer.recipient),won(t.transfer.amount)):'')+t.evidence.map(e=>`<p><strong>${esc(e.source)}</strong> · ${esc(e.detail)}</p>`).join('')+(t.reply?`<p>${esc(t.reply)}</p>`:`<form data-form="reply" data-id="${t.id}"><label>고객 채팅에 보낼 답변<textarea required name="reply"></textarea></label><button class="primary">답변 확정</button></form>`))).join(''):panel('접수 문의','접수된 문의가 없습니다.'));
}
function render() {
  main.innerHTML=role==='personal'?personal():role==='business'?business():staff();
  nav.innerHTML=(role==='personal'?['홈','계좌','이체','카드','전체'].map(item=>btn(item,'page:'+item,page===item)).join(''):'')+btn('AI 챗봇','chat-toggle',chatOpen);
  const prompts={personal:'지난달 월세 찾아줘',business:'미처리 중 10만 원 이상',staff:'접수 문의',admin:'지연 거래 상태'};
  chat.innerHTML=chatOpen?`<div class="panel"><div class="row"><h2>온결 AI</h2>${btn("채팅 닫기","chat-close")}</div><small>합성 데모 · 규칙 기반</small>${selected?`<p>선택 거래 · ${esc(state.transfers.find(t=>t.id===selected)?.recipient)}</p>`:''}<div class="messages" aria-live="polite">${messages()}</div><form data-form="chat"><label>메시지<input required name="text" placeholder="${prompts[role]}"></label><button class="primary">보내기</button></form>${chatTransfer()}${pending?.type==='inquire'?`<form data-form="ticket"><p>공유 거래 ${esc(pending.id)}</p><label>문의 내용<input name="subject" required></label><button class="primary">이 거래로 문의 접수</button></form>`:''}</div>`:'';
  const log=chat.querySelector('.messages');
  if (log) log.scrollTop=log.scrollHeight;
}
rolePicker.onchange=()=>run(()=>login(rolePicker.value));
document.addEventListener('click', event=>{
  const action=event.target.closest('[data-action]')?.dataset.action;
  if (!action) return;
  const [name,id]=action.split(':');
  if (name==='retry') return run(lastRetry);
  if (name==='print') return print();
  if (name==='page') { page=id; return render(); }
  if (name==='chat-toggle') {
    chatOpen=true;
    render();
    chat.querySelector('input[name="text"]')?.focus();
    return;
  }
  if (name==='chat-close') {
    chatOpen=false;
    render();
    nav.querySelector('[data-action="chat-toggle"]')?.focus();
    return;
  }
  if (name==='select') {selected=id;chatOpen=true;return render();}
  if (name==='chat-statement' && role==='personal') {
    statement=state.messages.find(item=>item.id===id)?.statement;
    if (statement) {page='계좌 서류';render();}
    return;
  }
  if (name==='inquire') {pending={type:'inquire',id};return render();}
  if (name==='dismiss-preview') {pending=undefined;return render();}
  const confirmationId=name==='rule-approve'?rule?.id:pending?.id;
  run(async()=>{
    if (name==='receipt') {receipt=await api(name,{id});page='확인증';return render();}
    if (name==='balance-statement') {
      statement=await api('statement',{kind:'balance'});
      page='계좌 서류';
      return render();
    }
    if (name==='card-preview') {pending={type:'card',...await api(name)};return render();}
    if (name==='cancel-preview') {pending={type:'cancel',...await api(name,{scheduleId:id})};return render();}
    await api(name,{id:confirmationId});
    pending=undefined;
    await refresh();
  });
});
document.addEventListener('submit',event=>{
  const form=event.target;
  if (!form.dataset.form) return;
  event.preventDefault();
  const data=new FormData(form);
  run(async()=>{
    switch(form.dataset.form) {
      case 'transfer': pending={type:'transfer',...await api('transfer-preview',{recipient:data.get('recipient'),amount:Number(data.get('amount'))})}; break;
      case 'statement':
        statement=await api('statement',{kind:'transactions',month:data.get('month')});
        page='계좌 서류';
        break;
      case 'schedule': pending={type:'schedule',...await api('schedule-preview',{recipient:data.get('recipient'),amount:Number(data.get('amount')),days:Number(data.get('days'))})}; break;
      case 'clock': await api('clock',{days:Number(data.get('days'))});break;
      case 'match': pending={type:'match',...await api('match-preview',{ids:data.getAll('ids')})}; break;
      case 'rule': rule=await api('rule-test',{text:data.get('text')}); break;
      case 'chat': {
        if (pending?.type==='chat-transfer' || pending?.type==='chat-match') pending=undefined;
        const text=data.get('text');
        const reply=await api('chat',{text,selected});
        if (reply.proposal) pending={type:role==='business'?'chat-match':'chat-transfer',...reply.proposal};
        break;
      }
      case 'ticket': await api('ticket',{subject:data.get('subject'),transferId:pending.id});pending=undefined;break;
      case 'reply': await api('reply',{id:form.dataset.id,reply:data.get('reply')});break;
    }
    await refresh();
  });
});
run(()=>login('personal'));
export {};
