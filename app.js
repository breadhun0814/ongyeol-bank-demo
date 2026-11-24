const main = document.querySelector('#main');
const chat = document.querySelector('#chat');
const nav = document.querySelector('#nav');
const rolePicker = document.querySelector('#role');
const notice = document.querySelector('#notice');
let token, state, pending, selected, rule, receipt, lastRetry, statement;
let page = '홈';
let role = 'personal';
const mobileView=matchMedia('(max-width: 900px)');
let chatOpen = !mobileView.matches;
let busy = false;
let aiStatus, aiParent;
let aiEvaluation;
let aiMode='rules';
let aiRuns=[];
let transferTab='instant', editingPlan, planHistory;
let workPlans=[], workTemplates=[], activeWork, workDraft;
let selectedInvoiceId;
let ledgerFilters={}, ledgerResult, selectedPayee='';
let loginHistory;
let transactionDetail;
let alertData,editingAlert;
let completionNotice;
let remittanceDraft;
let transcriptJobs=[], transcriptId, transcriptAudio;
let ticketAudio;
let financialData,financialFilters={period:'this-month',horizon:30};
const won = value => Number(value).toLocaleString('ko-KR') + '원';
const foreignAmount = (minor,currency,digits) => currency+' '+(minor/10**digits).toLocaleString('ko-KR',{minimumFractionDigits:digits,maximumFractionDigits:digits});
const esc = value => String(value ?? '').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const date = value => new Intl.DateTimeFormat('ko-KR',{timeZone:'Asia/Seoul',dateStyle:'medium',timeStyle:'short'}).format(new Date(value));
const btn = (label,action,primary=false) => `<button type="button" data-action="${action}" class="${primary?'primary':''}">${label}</button>`;
const subtitles={'나의 금융':'내 자산과 금융 업무를 한눈에 확인하세요.','내 계좌':'잔액부터 거래 내역과 서류 발급까지 한곳에서 확인하세요.','가상 이체':'받는 분과 금액을 입력하고, 내용을 확인한 뒤 확정해 주세요.','카드':'나의 체크카드 상태와 이용 설정을 관리하세요.','기업 입금 대조':'입금부터 정산까지, 기업의 자금 흐름을 확인하세요.','고객 문의 검토':'배정된 문의와 근거를 확인하고 고객에게 답변하세요.','시연 데이터 관리':'문의 배정과 가상 업무의 실행 환경을 관리하세요.'};
const heading = title => `<div class="page-heading"><div><p class="eyebrow">${role==='personal'?'개인뱅킹':role==='business'?'기업뱅킹':'업무센터'} <span>가상 금융 서비스</span></p><h1>${title}</h1><p class="page-description">${subtitles[title]||'필요한 금융 업무와 처리 결과를 확인하세요.'}</p></div></div>`;
const panel = (title,body) => `<section><div class="section-heading"><h2>${title}</h2></div>${body}</section>`;
const row = (a,b) => `<div class="row"><span>${a}</span><strong>${b}</strong></div>`;
const icon = name => `<svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${{
  home:'<path d="M3 10 12 3l9 7v10H3Z"/><path d="M9 20v-7h6v7"/>',
  account:'<rect x="3" y="5" width="18" height="15" rx="3"/><path d="M3 9h18m-5 5h2M7 5V3h10"/>',
  transfer:'<rect x="3" y="4" width="18" height="16" rx="3"/><path d="M7 9h10M7 15h6"/><circle cx="17" cy="15" r="1"/>',
  card:'<rect x="2" y="5" width="20" height="14" rx="3"/><path d="M2 10h20M6 15h4"/>',
  all:'<rect x="3" y="3" width="7" height="7" rx="2"/><rect x="14" y="3" width="7" height="7" rx="2"/><rect x="3" y="14" width="7" height="7" rx="2"/><rect x="14" y="14" width="7" height="7" rx="2"/>',
  chat:'<path d="M21 11.5a8.5 8.5 0 0 1-8.5 8.5H4l-1 2V11.5A8.5 8.5 0 0 1 11.5 3H13a8 8 0 0 1 8 8.5Z"/><path d="M7 10h10M7 14h6"/>',
  document:'<path d="M6 3h8l4 4v14H6Z"/><path d="M14 3v5h4M9 12h6m-6 4h6"/>',
  calendar:'<rect x="3" y="5" width="18" height="16" rx="3"/><path d="M7 3v4m10-4v4M3 11h18m-14 4h3m4 0h3"/>',
  bell:'<path d="M5 17h14l-2-3V9a5 5 0 0 0-10 0v5ZM10 21h4"/>',
  shield:'<path d="M12 3 4 6v6c0 4 8 9 8 9s8-5 8-9V6Z"/><path d="m8 12 3 3 5-6"/>',
  close:'<path d="m6 6 12 12M6 18 18 6"/>'
}[name]||''}</svg>`;
const navButton=(label,name,action,active=false)=>`<button type="button" data-action="${action}" class="nav-item ${active?'is-active':''}" ${active?'aria-current="page"':''}>${icon(name)}<span>${label}</span></button>`;
const retryKeys = new Map();
async function api(name, input={}) {
  const body=JSON.stringify(input);
  const signature=token+':'+name+':'+body;
  const mutation=!['login','state','receipt','statement','rule-test','ai-status','ai-list','ai-evaluation','ai-ticket-draft','work-list','work-get','work-parse','recurring-history','ledger-search','advice-candidates','advice-mail','transaction-details','attachment-read','alert-list','login-history','financial-summary','remittance-draft-get','stt-list','stt-audio','stt-ticket-audio'].includes(name) && !name.endsWith('-preview');
  if (mutation && !retryKeys.has(signature)) retryKeys.set(signature,crypto.randomUUID());
  const headers={'Content-Type':'application/json',Authorization:'Bearer '+token};
  if (mutation) headers['Idempotency-Key']=retryKeys.get(signature);
  let response,result;
  try{response=await fetch('/api/'+name,{method:'POST',headers,body});}
  catch{throw new Error('서버에 연결하지 못했습니다. 연결을 확인한 뒤 같은 요청을 다시 시도해 주세요.');}
  try{result=await response.json();}
  catch{throw new Error('서버 응답을 확인하지 못했습니다. 같은 요청을 다시 시도해 주세요.');}
  if (response.ok || response.status<500) retryKeys.delete(signature);
  if (!response.ok) {const error=new Error(result.error||'요청을 처리하지 못했습니다.');error.status=response.status;throw error;}
  return result;
}
async function refresh() {
  state = await api('state');
  if(ticketAudio&&!state.tickets?.some(ticket=>ticket.id===ticketAudio.id&&ticket.voiceShare?.includeOriginal)){
    URL.revokeObjectURL(ticketAudio.url);ticketAudio=undefined;
  }
  if(role==='personal'&&ledgerResult)ledgerResult=await api('ledger-search',ledgerFilters);
  if(role==='personal'&&page==='금융 생활')financialData=await api('financial-summary',financialFilters);
  if(role==='personal'&&page==='맞춤 알림')alertData=await api('alert-list');
  aiRuns=(await api('ai-list')).workflows;
  if(['personal','business'].includes(role)) {const saved=await api('work-list');workPlans=saved.plans;workTemplates=saved.templates;if(activeWork)activeWork=workPlans.find(p=>p.id===activeWork.id)||activeWork;}
  render();
}
async function run(action) {
  if (busy) return;
  completionNotice=undefined;main.querySelector('.completion-notice')?.remove();
  busy=true;
  rolePicker.disabled=true;
  notice.textContent='처리 중…';
  try {
    await action();
    notice.textContent='';
    lastRetry=undefined;
  } catch(error) {
    lastRetry=action;
    notice.replaceChildren(document.createTextNode(error.message+' '));
    notice.insertAdjacentHTML('beforeend',btn('다시 시도','retry'));
  } finally { busy=false;rolePicker.disabled=false; }
}
async function login(nextRole) {
  const next=nextRole.split('-')[0];
  const session=await api('login',{role:next,username:nextRole.includes('-')?nextRole:next+'-1',password:'demo-bank'});
  token=session.token;
  role=next;
  page='홈';
  pending=selected=rule=receipt=statement=editingPlan=planHistory=undefined;
  transferTab='instant';
  workPlans=[];workTemplates=[];activeWork=workDraft=undefined;
  selectedInvoiceId=undefined;
  ledgerFilters={};ledgerResult=undefined;selectedPayee='';
  loginHistory=undefined;
  transactionDetail=undefined;
  alertData=editingAlert=undefined;
  financialData=undefined;financialFilters={period:'this-month',horizon:30};
  remittanceDraft=undefined;
  if(transcriptAudio)URL.revokeObjectURL(transcriptAudio);
  transcriptJobs=[];transcriptId=transcriptAudio=undefined;
  if(ticketAudio)URL.revokeObjectURL(ticketAudio.url);
  ticketAudio=undefined;
  aiStatus=await api('ai-status');
  aiEvaluation=await api('ai-evaluation');
  aiMode=aiStatus.ready?'local':'rules';
  await refresh();
  const lastEdit=state.messages.findLast(message=>message.directFilterEdit);
  const recentRuns=lastEdit?aiRuns.filter(item=>item.startedAtMs>Date.parse(lastEdit.at)):aiRuns;
  aiParent=recentRuns.find(item=>item.status==='awaiting')?.id || recentRuns[0]?.id;
  if (mobileView.matches && aiRuns.some(item=>item.status==='awaiting')) {chatOpen=true;render();}
}
function transactions() {
  return state.transfers.length?`<div class="transaction-list">${state.transfers.slice(0,5).map(t=>`<div class="transaction-item"><span class="transaction-icon">${icon('transfer')}</span><div class="transaction-info"><strong>${esc(t.recipient)}</strong><span>${date(t.at)} · 가상 이체</span></div><div class="transaction-amount"><strong>${won(t.amount)}</strong>${btn('거래 선택','select:'+t.id)}</div></div>`).join('')}</div>`:`<div class="empty-state">${icon('document')}<p>최근 가상 이체가 없습니다.</p><span>이체 후 거래 내역과 확인증을 여기서 확인할 수 있어요.</span>${btn('첫 이체 시작','page:이체')}</div>`;
}
function ledgerPanel(){
  const result=ledgerResult||state.ledger,f=ledgerFilters;
  const options=(values,current)=>Object.entries(values).map(([value,label])=>`<option value="${value}" ${value===(current||'all')?'selected':''}>${label}</option>`).join('');
  const form=`<details class="ledger-filters" ${ledgerResult?'open':''}><summary>기간·금액·거래처 필터</summary><form data-form="ledger"><div class="form-grid"><label>시작일<input name="fromDate" type="date" value="${esc(f.fromDate||'')}"></label><label>종료일<input name="toDate" type="date" value="${esc(f.toDate||'')}"></label><label>최소 금액 (원)<input name="minAmount" type="number" min="0" max="100000000" step="1" value="${f.minAmount??''}"></label><label>최대 금액 (원)<input name="maxAmount" type="number" min="0" max="100000000" step="1" value="${f.maxAmount??''}"></label><label>받는 분·가맹점<input name="name" maxlength="40" value="${esc(f.name||'')}"></label><label>거래 종류<select name="kind">${options({all:'전체',transfer:'이체',card:'카드',savings:'예금 이동'},f.kind)}</select></label><label>입출금 구분<select name="direction">${options({all:'전체',debit:'출금',credit:'입금·취소 금액 복구'},f.direction)}</select></label></div><div class="buttons"><button class="primary">거래 조회</button>${btn('필터 초기화','ledger-reset')}</div></form></details>`;
  const rows=result.transactions.map(t=>`<article class="ledger-entry"><div class="transaction-icon">${icon(t.kind==='card'?'card':'transfer')}</div><div class="transaction-info"><strong>${esc(t.name)}</strong><span>${date(t.at)} · ${t.kind==='card'?'카드':t.kind==='savings'?'예금 이동':'이체'}</span><small>${esc(t.status)}${t.alias?' · 원본 '+esc(t.originalName):''}${t.kind==='card'?' · '+cardCategories[t.category]:''}</small></div><div class="transaction-amount"><strong class="${t.direction==='credit'?'credit':''}">${t.direction==='credit'?'+':'−'}${won(t.amount)}</strong>${t.kind==='transfer'?btn('거래 선택','select:'+t.sourceId):t.kind==='savings'?btn('예금 내역','page:예금 상품'):btn('카드 내역','page:카드')}${btn('표시·분류','transaction-edit:'+encodeURIComponent(t.id))}</div></article>`).join('');
  return panel('거래내역',form+`<div class="ledger-summary"><span>조회 ${result.total}건</span><span>출금 ${won(result.debitTotal)}</span><span>입금·복구 ${won(result.creditTotal)}</span></div><p class="muted">${esc(result.dateBasis)} · 가상 이체·카드 승인/취소·예금 원금/이자 이동 기록</p>`+(rows||'<div class="empty-state">'+icon('document')+'<p>조회 조건에 맞는 거래가 없습니다.</p></div>')+(result.nextOffset!==null?btn('이전 내역 더 보기','ledger-more'):'')+`<small class="muted">조회 시점 ${date(result.asOf)} · 원장 v${result.version}</small>`);
}
function payeesPage(){
  return panel('받는 분 즐겨찾기',`<p class="muted">가상 이체의 받는 분 이름을 최대 20명까지 저장합니다.</p><form data-form="payee"><label>받는 분 이름<input name="name" required maxlength="40"></label><label>표시 이름 (선택)<input name="alias" maxlength="40" placeholder="예: 월세"></label><button>받는 분 저장</button></form>`+state.payees.map(p=>`<div class="saved-work">${row(esc(p.alias||p.name),p.alias?esc(p.name):'')}<div class="buttons">${btn('이 받는 분으로 이체','payee-use:'+p.id,true)}${btn('즐겨찾기 삭제','payee-delete:'+p.id)}</div></div>`).join('')+(!state.payees.length?'<p class="muted">아직 저장한 받는 분이 없습니다.</p>':''));
}
function details(evidence) {
  if (!evidence) return '';
  const sources=(evidence.documents??[]).map(doc=>
    `<p><strong>${esc(doc.title)} · ${esc(doc.article)} · v${esc(doc.version)}</strong><br>적용 시작일 ${esc(doc.effective)}<br>${esc(doc.text)}</p>`).join('');
  const revision=evidence.previousDocumentId?`<p>이전 문서 ${esc(evidence.previousDocumentId)} · 개정 사유 ${esc(evidence.reason)}</p>`:'';
  const trace=evidence.trace;
  const quotes=(evidence.quotes||[]).map(q=>`<blockquote><p>${esc(q.quote)}</p><small>${esc(q.documentId)} · ${q.sentence}번 문장 · 서버 원문</small></blockquote>`).join('');
  const traceHtml=trace?`<p>${esc(trace.intent)} · ${esc(trace.tool)}<br>적용 기준일 ${esc(trace.asOf)} · 결과 ${esc(trace.count)}건 · ${esc(trace.elapsedMs)}ms</p>`:'';
  return `<details><summary>조회 범위·근거 보기</summary><p>${esc(evidence.scope)}</p><p>${date(evidence.at)} · 데이터 v${evidence.version}</p><p>근거 ID ${evidence.ids.map(esc).join(', ') || '조회 결과 0건'}</p>${revision}${quotes}${sources}${traceHtml}<small>${esc(evidence.model)}</small></details>`;
}
function transferScopeChanges(changes) {
  if(!changes)return '';
  const labels={month:'조회 월',recipient:'받는 분',min:'최소 금액',max:'최대 금액'};
  const statuses={changed:'변경',cleared:'해제',retained:'유지'};
  return Object.entries(statuses).map(([state,label])=>{
    const fields=Object.keys(labels).filter(key=>changes[key]===state).map(key=>labels[key]);
    return fields.length?`<p class="muted transfer-filter-change">${label} · ${fields.join(', ')}</p>`:'';
  }).join('');
}
function messages() {
  const log=state.messages;
  const latestSearch=log.findLast(message=>message.type==='transfer-search');
  return log.map(m=>{
    const prior=log.find(p=>p.id===m.prior);
    const items=m.items?.length?`<ol>${m.items.map(item=>`<li>${esc(item.recipient)} · ${won(item.amount)} ${btn('이 거래 선택','select:'+item.id)}</li>`).join('')}</ol>`:'';
    const filters=m.type==='transfer-search'&&m.evidence?.scope?`<p class="muted transfer-search-scope">조회 조건 · ${esc(m.evidence.scope)}</p>${transferScopeChanges(m.filterChanges)}`:'';
    const edit=role==='personal'&&m===latestSearch&&m.filters?`<details><summary>조회 조건 수정</summary>
      <form data-form="transfer-query"><label>조회 월 (선택)<input name="month" type="month" value="${esc(m.filters.month)}"></label>
        <label>받는 분 (선택)<input name="recipient" maxlength="40" value="${esc(m.filters.recipient)}"></label>
        <label>최소 금액 (원)<input name="min" type="number" min="1" max="100000000" value="${esc(m.filters.min)}"></label>
        <label>최대 금액 (원)<input name="max" type="number" min="0" max="100000000" value="${esc(m.filters.max)}"></label>
        <button>수정한 조건으로 조회</button></form></details>`:'';
    const deposits=m.deposits?.length?`<ul>${m.deposits.map(item=>`<li>${esc(item.id)} · ${won(item.amount)}</li>`).join('')}</ul>`:'';
    const document=(m.statement?btn(m.statement.contract?.kind==='installment'?'발급한 적금 증명서 열기':m.statement.kind==='term-deposit'?'발급한 예금 증명서 열기':'발급한 잔액증명서 열기','chat-statement:'+m.id):'')+(m.remittanceForm?btn('채팅에서 초안 작성','chat-remittance-start'):'')+(m.remittanceDraftId?btn('저장한 해외송금 초안 열기','remittance-draft:'+m.remittanceDraftId):'')+(m.workPlanId?btn('업무 계획 열기','work-open:'+m.workPlanId):'')+(m.correctionId?btn('정정 보고서','page:'+m.correctionId):'');
    return `<div class="bubble ${m.user?'mine':''} ${prior?'correction':''}"><p>${esc(m.text)}</p>${filters}${edit}${m.type==='ticket-evidence-request'?btn('고객 문의에서 제출','page:고객 문의'):''}${items}${deposits}${details(m.evidence)}${aiDetails(m.ai)}${document}${prior?`<details><summary>이전 답변</summary><p>${esc(prior.text)}</p></details>`:''}${m.transferId?`<div class="buttons">${btn('이체확인증','receipt:'+m.transferId)} ${btn('이 거래에 문의','inquire:'+m.transferId)}</div>`:''}</div>`;
  }).join('');
}
function aiDetails(ai) {
  if (!ai) return '';
  return `<details><summary>AI 처리 기록</summary><p>${esc(ai.mode==='local'?'실제 로컬 모델 추론':ai.mode==='rules'?'규칙 기반 대체':ai.mode)} · ${esc(ai.model)}</p>${ai.warning?`<p>${esc(ai.warning)}</p>`:''}${ai.retrieval?`<p>검색 ${esc(ai.retrieval.method)} · 적용일 ${esc(ai.retrieval.asOf)}${ai.retrieval.fallback?' · '+esc(ai.retrieval.fallback):''}</p>`:''}<ol>${(ai.trace||[]).map(item=>`<li>${esc(item.node)} · ${esc(item.elapsedMs)}ms${item.corrected?'<p>모델 추출을 원문의 명시 조건으로 보정했습니다.</p>':''}${item.extracted?`<pre>${esc(JSON.stringify(item.extracted,null,2))}</pre>`:''}${item.documentIds?'<p>근거 '+item.documentIds.map(esc).join(', ')+'</p>':''}</li>`).join('')}</ol><p>앱의 모델 설정 · 로컬 기본 모델</p></details>`;
}
function aiWorkflows() {
  return aiRuns.filter(item=>['awaiting','failed','running'].includes(item.status)).slice(0,5).map(item=>{
    const p=item.proposal;
    const label=item.operation==='transfer-confirm'?'AI 이체 확정':item.operation==='card-confirm'?'AI 카드 변경 확정':
      item.operation==='batch-match-confirm'?'AI 일괄 정산 확정':'AI 정산 확정';
    const retryLabel=item.failureKind==='refresh-approval'?'최신 내용으로 다시 확인':'실패 단계 다시 시도';
    const content=p?(p.recipient?row('받는 분',esc(p.recipient))+row('가상 금액',won(p.amount)):'')+
      (item.operation==='card-confirm'?row('변경 후 카드 상태',p.locked?'잠금':'이용 가능'):'')+
      (p.matches?batchMatchRows(p):p.total?row('대상 청구서',esc(p.invoiceId||'INV-204'))+row('정산 금액',won(p.total))+row('포함 입금',p.ids.map(esc).join(', '))+row('확정 후 미수금',won(p.remaining)):'')+
      (p.balance!==undefined?row('이체 후 잔액',won(p.balance-p.amount)):''):'';
    return `<section data-workflow="${esc(item.id)}"><h2>${item.status==='awaiting'?'AI 업무 승인 대기':'AI 업무 재개'}</h2><p>${esc(item.status==='awaiting'?'확정 전에는 원장이 변경되지 않습니다.':item.text)}</p>${content}${aiDetails(item.ai)}<div class="buttons">${item.status==='awaiting'?btn(label,'ai-approve:'+item.id,true)+btn('이 AI 업무 취소','ai-cancel:'+item.id):btn(retryLabel,'ai-retry:'+item.id)}</div></section>`;
  }).join('');
}
function aiEvaluationPage() {
  const e=aiEvaluation;
  if (!e?.evaluated) return heading('로컬 AI 평가 기록')+panel('평가 상태','<p>저장된 평가 결과가 없습니다.</p>');
  const names={keyword:'키워드',vector:'벡터',hybrid:'하이브리드'};
  const threshold=e.thresholdExperiment;
  const experiment=threshold?panel('이후 검색 기준 실험',`<p>${esc(threshold.description)}</p><table><thead><tr><th>기준</th><th>관련 문서 발견</th><th>대상 밖 빈 결과</th></tr></thead><tbody>${Object.entries(threshold.results).map(([t,r])=>`<tr><td>${t}</td><td>${r.relevantCorrect}/${r.relevantTotal}</td><td>${r.noAnswerCorrect}/${r.noAnswerTotal}</td></tr>`).join('')}</tbody></table><p>${esc(threshold.limitation)}</p>`):'';
  const grounding=e.groundingExperiments?.length?panel('근거 인용 방식의 실제 회귀 검사',`<p>개인용 문서 9개 · 같은 합성 질문을 재검사한 개발 기록입니다.</p><table><thead><tr><th>방식</th><th>출처·원문 검사</th><th>근거 부족 확인</th></tr></thead><tbody>${e.groundingExperiments.map(r=>`<tr><td>${esc(r.label)}</td><td>${r.summary.sourceAndQuoteChecks}/${r.summary.sourceCases}</td><td>${r.summary.abstentionChecks}/${r.summary.abstentionCases}</td></tr>`).join('')}</tbody></table><p>문장 번호를 고르면 서버가 원문을 인용합니다. 인용 일치는 답변의 모든 의미가 정확하다는 보장이 아니며, 독립적인 사람 검토를 받지 않았습니다.</p>`):'';
  const extensions=e.extensionExperiments?.length?panel('새 계좌·기업 요청의 실제 회귀 기록',`<table><thead><tr><th>개발 단계</th><th>원시 추출</th><th>서버 업무</th></tr></thead><tbody>${e.extensionExperiments.map(r=>`<tr><td>${esc(r.label)}</td><td>${r.raw.matchedCases}/${r.raw.count}</td><td>${r.flows.passedCases}/${r.flows.count}</td></tr>`).join('')}</tbody></table><p>같은 합성 문장으로 재검사했습니다. 입금 ID 안내를 바꾼 뒤 원시 추출은 낮아졌습니다. 서버의 명시 조건 대조 후 업무 동작과 모델 자체 추출을 구분하며, 모델 성능 향상이나 독립 시험 결과를 뜻하지 않습니다.</p>${e.extensionExperiments.map(r=>`<details><summary>${esc(r.label)}의 실패 기록</summary>${r.rawFailures.map(f=>`<p>${esc(f.query)}</p><pre>${esc(JSON.stringify({expected:f.expected,actual:f.actual},null,2))}</pre>`).join('')}${r.flowFailures.map(f=>`<p>업무: ${esc(f.query)} · ${esc(f.status)}</p>`).join('')}${!r.rawFailures.length&&!r.flowFailures.length?'<p>이 측정의 실패 없음</p>':''}</details>`).join('')}`):'';
  return heading('로컬 AI 평가 기록')+panel('실제로 실행한 소규모 합성 평가',`<p>${esc(e.recordedAt)} · ${esc(e.source)}</p><p>${esc(e.dataset)}</p><p>${esc(e.model)} · 버전 ${esc(e.modelDigest.slice(0,12))}</p><p>아래 초기 평가: 문서 ${e.corpusSize}개 · 벡터 기준 ${esc(e.baselineParameters?.vectorThreshold)}. 이후 실험과 구분합니다.</p>`)+
    panel('원시 모델 추출',row('지정 정답 필드가 모두 맞은 사례',e.extraction.correct+'/'+e.extraction.total)+'<p>원문 대조로 보정하기 전의 모델 출력입니다. 파인튜닝은 실행하지 않았습니다.</p>')+
    panel('검색 비교',`<p>권한·적용일을 통과한 개인 고객용 합성 문서 ${esc(e.corpusSize)}개</p><table><thead><tr><th>방식</th><th>관련 질문 Recall@3</th><th>대상 밖 빈 결과</th></tr></thead><tbody>${Object.entries(e.search).map(([name,s])=>`<tr><td>${names[name]}</td><td>${s.correct}/${s.total}</td><td>${s.noAnswerCorrect}/${s.noAnswerTotal}</td></tr>`).join('')}</tbody></table><p>이번 검사에서는 하이브리드 개선 효과가 확인되지 않았습니다.</p>`)+
    experiment+grounding+extensions+panel('초기 평가 실패 사례',e.failures.map(item=>`<details><summary>${esc(item.kind)} · ${esc(item.query)}</summary><p>예상</p><pre>${esc(JSON.stringify(item.expected,null,2))}</pre><p>실제</p><pre>${esc(JSON.stringify(item.actual,null,2))}</pre></details>`).join(''));
}
function chatTransfer() {
  if (pending?.type==='chat-batch-match') return panel('채팅 일괄 정산 미리보기',
    batchMatchRows(pending)+'<div class="buttons">'+btn('채팅 일괄 정산 확정','batch-match-confirm',true)+btn('미리보기 닫기','dismiss-preview')+'</div>');
  if (pending?.type==='chat-match') return panel('채팅 정산 미리보기',
    row('대상 청구서',esc(pending.invoiceId||'INV-204'))+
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
const repeatLabel=p=>`${p.interval}${{day:'일',week:'주',month:'개월'}[p.unit]}마다`;
function recurring() {
  const p=editingPlan||{};
  const tomorrow=new Date(state.clockDate+'T12:00:00Z');tomorrow.setUTCDate(tomorrow.getUTCDate()+1);
  const preview=pending?.type?.startsWith('recurring')?pending:undefined;
  const unitOptions=Object.entries({month:'개월',week:'주',day:'일'}).map(([value,label])=>`<option value="${value}" ${p.unit===value?'selected':''}>${label}</option>`).join('');
  const form=`<p class="muted">모의 날짜 ${esc(state.clockDate)} 기준 · 관리자의 모의 시계 진행 시 실행됩니다.</p><form data-form="recurring" data-plan-id="${esc(p.id||'')}"><div class="form-grid"><label>받는 분<input name="recipient" required maxlength="40" value="${esc(p.recipient||'')}"></label><label>회차별 금액 (원)<input name="amount" type="number" required min="1" max="100000000" step="1" value="${esc(p.amount||'')}"></label><label>첫 실행일<input name="firstDate" type="date" required min="${tomorrow.toISOString().slice(0,10)}" value="${esc(p.nextDate||tomorrow.toISOString().slice(0,10))}"></label><label>간격<input name="interval" type="number" min="1" max="12" step="1" required value="${p.interval||1}"></label><label>주기<select name="unit">${unitOptions}</select></label><label>앞으로 실행할 횟수<input name="remainingRuns" type="number" min="1" max="60" step="1" required value="${p.remainingRuns||12}"></label></div><p class="form-help">매월 같은 날짜에 실행하며, 해당 날짜가 없는 달은 말일에 실행합니다. 잔액 부족 회차는 재시도하지 않고 다음 회차로 넘어갑니다.</p><div class="buttons"><button class="primary">${p.id?'반복 이체 변경 미리보기':'반복 이체 미리보기'}</button>${p.id?btn('편집 취소','recurring-edit-cancel'):''}</div></form>`;
  const previewHtml=!preview?'':panel(preview.type==='recurring-stop'?'반복 이체 해지 확인':'반복 이체 내용 확인',
    preview.type==='recurring-stop'?row('받는 분',esc(preview.previous.recipient))+row('해지 후','남은 회차 실행 중지 · 기존 이력 보존')+btn('반복 이체 해지 확정','recurring-stop-confirm',true):
    (preview.previous?row('변경 전',esc(preview.previous.recipient)+' · '+won(preview.previous.amount)+' · '+repeatLabel(preview.previous)):'')+row('받는 분',esc(preview.recipient))+row('회차별 금액',won(preview.amount))+row('첫 실행일',esc(preview.firstDate))+row('주기',repeatLabel(preview))+row('앞으로 시도할 횟수',preview.remainingRuns+'회')+row('예정 금액 합계',won(preview.estimatedTotal))+'<p class="muted">현재 잔액을 미리 차감하지 않습니다. 실행일의 잔액에 따라 처리 결과가 달라집니다.</p>'+btn(preview.type==='recurring-update'?'반복 이체 변경 확정':'반복 이체 등록 확정',preview.type+'-confirm',true));
  const plans=(state.recurringPlans||[]).map(item=>`<article class="repeat-plan"><div class="section-heading"><h3>${esc(item.recipient)}</h3><span class="status-tag">${esc(item.status)}</span></div><p class="repeat-amount">${won(item.amount)} <small>· ${repeatLabel(item)}</small></p>${row('다음 실행일',esc(item.nextDate||'실행 종료'))}${row('처리한 회차 / 총 회차',item.processed+' / '+item.totalRuns+'회')}<div class="buttons">${item.status==='진행 중'?btn('변경','recurring-edit:'+item.id)+btn('해지','recurring-stop-preview:'+item.id):''}${btn('실행·변경 이력','recurring-history:'+item.id)}</div></article>`).join('');
  return panel(p.id?'반복 이체 변경':'새 반복 이체',form)+previewHtml+panel('나의 반복 이체',plans||'<p class="muted">등록한 반복 이체가 없습니다.</p>')+recurringHistory();
}
function recurringHistory() {
  const h=planHistory;if(!h)return '';
  return panel(esc(h.plan.recipient)+' · 실행·변경 이력',`<div class="buttons">${btn('이력 닫기','recurring-history-close')}</div><h3>회차별 처리</h3>${h.executions.length?h.executions.map(e=>`<div class="history-entry">${row(e.occurrence+'회차 · '+esc(e.dueDate),esc(e.status))}${row(esc(e.recipient),won(e.amount))}${e.transferId?btn('이체확인증','receipt:'+e.transferId):'<small>출금되지 않았습니다.</small>'}</div>`).join(''):'<p>아직 실행한 회차가 없습니다.</p>'}${h.beforeOccurrence?btn('이전 회차 더 보기','recurring-history-more:'+h.plan.id):''}<h3>등록·변경·해지</h3>${h.changes.map(c=>`<details class="history-entry"><summary>${esc(c.action)} · ${date(c.at)}</summary>${c.before?row('이전',esc(c.before.recipient)+' · '+won(c.before.amount)+' · '+repeatLabel(c.before)):''}${row('이후',esc(c.after.recipient)+' · '+won(c.after.amount)+' · '+repeatLabel(c.after))}${row('계획 상태',esc(c.after.status))}${row('당시 예정 회차',c.after.remainingRuns+'회')}${row('변경 주체',esc(c.by))}</details>`).join('')}${h.olderChangesOmitted?'<p class="muted">최근 변경 50건을 표시합니다.</p>':''}`);
}
function transferPage() {
  const tabs=`<div class="transfer-tabs" aria-label="이체 종류">${[['instant','즉시 이체'],['schedule','1회 예약'],['recurring','반복 이체'],['payees','받는 분']].map(([id,label])=>`<button data-action="transfer-tab:${id}" type="button" aria-pressed="${transferTab===id}">${label}</button>`).join('')}</div>`;
  const instant=panel('즉시 이체',`<form data-form="transfer"><label>받는 분<input name="recipient" required maxlength="40" placeholder="예시 홍길동"></label><label>금액 (원)<input name="amount" type="number" required min="1" step="1" placeholder="50000"></label><button class="primary">이체 미리보기</button></form>`)+(pending?.type==='transfer'?panel('이체 내용을 확인해 주세요',row(esc(pending.recipient),won(pending.amount))+row('이체 후 잔액',won(pending.balance-pending.amount))+btn('가상 이체 확정','transfer-confirm',true)):'');
  return heading('가상 이체')+tabs+(transferTab==='payees'?payeesPage():transferTab==='recurring'?recurring():transferTab==='schedule'?schedules():instant);
}
const workKinds={'transfer':'가상 이체','card':'카드 잠금·해제','balance-document':'잔액증명서 발급','transactions-document':'이체 거래내역서 발급','balance-query':'잔액 조회','transactions-query':'이체·카드 거래 조회','settlement':'기업 입금 정산','batch-settlement':'여러 청구서 일괄 정산','receivables-query':'기업 미수금 조회','settlement-report':'정산 보고서 확인'};
const businessKinds=['settlement','batch-settlement','receivables-query','settlement-report'];
const periods={'all':'전체 기간','this-month':'이번 달','last-month':'지난달'};
const defaultStep=kind=>kind==='transfer'?{kind,recipient:'',amount:10000}:kind==='card'?{kind,locked:true}:['transactions-document','transactions-query'].includes(kind)?{kind,period:'last-month'}:kind==='settlement'?{kind,invoiceId:selectedInvoiceId||state.invoices[0]?.id,selection:'matching-unprocessed',period:'all'}:kind==='settlement-report'?{kind,sourceStep:1}:{kind};
function stepDescription(d) {
  if(d.kind==='batch-settlement')return [esc(d.depositId),...(d.targets??[]).map(t=>esc(t.invoiceId)+' '+won(t.amount))].filter(Boolean).join(' · ');
  if(d.kind==='settlement')return `${esc(d.invoiceId)} · ${d.selection==='explicit'?esc(d.ids.join(' + ')):periods[d.period]+' · 시작 시점의 번호 일치 미처리 입금'}${d.overrideReason?' · 수동 대조: '+esc(d.overrideReason):''}`;
  if(d.kind==='receivables-query')return '미수금 조회 · '+esc(d.invoiceId||'전체 청구서');
  if(d.kind==='settlement-report')return d.sourceStep?`${d.sourceStep}단계에서 확정한 정산 보고서`:esc(d.settlementId)+' 정산 보고서';
  return d.kind==='transfer'?`${esc(d.recipient)} · ${won(d.amount)}`:d.kind==='card'?(d.locked?'카드 잠금':'카드 잠금 해제'):['transactions-document','transactions-query'].includes(d.kind)?periods[d.period]+' · '+workKinds[d.kind]:workKinds[d.kind];
}
function captureWorkDraft() {
  const form=document.querySelector('form[data-form="work-editor"]');if(!form||!workDraft)return;
  const data=new FormData(form);workDraft.name=data.get('name');
  workDraft.steps=workDraft.steps.map((old,index)=>{
    if(index<(workDraft.frozen||0))return old;
    const kind=data.get('kind-'+index)||old.kind;
    if(kind==='transfer')return {kind,recipient:data.get('recipient-'+index)||'',amount:Number(data.get('amount-'+index))};
    if(kind==='card')return {kind,locked:data.get('locked-'+index)==='true'};
    if(['transactions-document','transactions-query'].includes(kind))return {kind,period:data.get('period-'+index)||'all'};
    if(kind==='settlement'){
      const selection=data.get('selection-'+index)||'matching-unprocessed';
      return {kind,invoiceId:data.get('invoiceId-'+index),selection,...(selection==='explicit'?{ids:(data.get('ids-'+index)||'').split(/[\s,]+/).filter(Boolean),overrideReason:data.get('overrideReason-'+index)||''}:{period:data.get('period-'+index)||'all'})};
    }
    if(kind==='batch-settlement')return {kind,depositId:data.get('depositId-'+index),targets:batchTargets(data,'batch-'+index+':'),overrideReason:data.get('overrideReason-'+index)||''};
    if(kind==='receivables-query')return {kind,...(data.get('invoiceId-'+index)?{invoiceId:data.get('invoiceId-'+index)}:{})};
    if(kind==='settlement-report')return data.get('reportMode-'+index)==='record'?{kind,settlementId:data.get('settlementId-'+index)}:{kind,sourceStep:Number(data.get('sourceStep-'+index))};
    return {kind};
  });
}
function invoiceOptions(value,all=false){
  return (all?`<option value="">전체 청구서</option>`:'')+state.invoices.map(i=>`<option value="${esc(i.id)}" ${i.id===value?'selected':''}>${esc(i.id)} · ${esc(i.customer)} · 미수 ${won(i.amount-i.paid)}</option>`).join('');
}
function businessWorkFields(s,i){
  if(s.kind==='batch-settlement')return `<label>일괄 배분 입금 ID<input name="depositId-${i}" required maxlength="100" value="${esc(s.depositId)}"></label>
    <p class="muted">청구서 2~10개의 배분액을 입력하세요. 새 실행마다 미배분 잔액과 미수금을 다시 확인합니다.</p>
    ${batchTargetFields(state.invoices,'batch-'+i+':',s.targets)}
    <label>일괄 수동 대조 사유<input name="overrideReason-${i}" maxlength="240" value="${esc(s.overrideReason)}"></label>`;
  if(s.kind==='settlement-report'){const record=s.settlementId!==undefined&&s.settlementId!==null;return `<label>보고서 대상<select name="reportMode-${i}" data-work-report-mode="${i}"><option value="source" ${!record?'selected':''}>앞선 정산 단계에서 만든 보고서</option><option value="record" ${record?'selected':''}>기존 정산 보고서 지정</option></select></label>`+(record?`<label>기존 정산 기록<select name="settlementId-${i}" required>${!state.settlements.length?'<option value="">정산 기록 없음</option>':''}${state.settlements.map(r=>`<option value="${esc(r.id)}" ${s.settlementId===r.id?'selected':''}>${esc(r.invoiceId)} · ${won(r.total)} · ${date(r.at)}${r.reversedBy?' · 정정됨':''}</option>`).join('')}</select></label>`:`<label>앞선 정산 단계 번호<input name="sourceStep-${i}" type="number" min="1" max="${Math.max(1,i)}" step="1" value="${s.sourceStep||1}" required></label><p class="muted">이 단계 앞의 정산 단계 번호를 입력합니다. 새 실행에서도 해당 단계가 만든 보고서를 연결합니다.</p>`);}
  const invoice=`<label>대상 청구서<select name="invoiceId-${i}">${invoiceOptions(s.invoiceId,s.kind==='receivables-query')}</select></label>`;
  if(s.kind==='receivables-query')return invoice;
  return invoice+`<label>입금 선택 방식<select name="selection-${i}" data-work-selection="${i}"><option value="matching-unprocessed" ${s.selection==='matching-unprocessed'?'selected':''}>실행을 만들 때 번호가 일치하는 미처리 입금</option><option value="explicit" ${s.selection==='explicit'?'selected':''}>입금 ID를 직접 지정</option></select></label>`+(s.selection==='explicit'?`<label>입금 ID (공백 또는 쉼표로 구분)<input name="ids-${i}" value="${esc((s.ids||[]).join(' '))}" required></label><label>번호 누락·불일치 수동 대조 사유<input name="overrideReason-${i}" maxlength="240" value="${esc(s.overrideReason)}"></label>`:`<label>입금일 기준 기간<select name="period-${i}">${Object.entries(periods).map(([value,label])=>`<option value="${value}" ${s.period===value?'selected':''}>${label}</option>`).join('')}</select></label><p class="muted">입금일이 없는 기존 합성 입금은 전체 기간에서만 선택됩니다. 시작 후 입금은 이번 실행에 추가되지 않습니다.</p>`);
}
function workEditor() {
  if(!workDraft)return panel('새 업무 계획',`<form data-form="work-parse"><label>여러 업무를 한 문장으로 입력<input required name="text" maxlength="500" placeholder="${role==='business'?'INV-204 미처리 입금 정산하고 미수금 알려줘':'홍길동에게 5만원 보내고 카드 잠가줘'}"></label><button>규칙 기반으로 단계 나누기</button></form><p class="muted">${role==='business'?'청구서별 입금 정산·미수금 조회·앞선 정산 보고서를 지원합니다.':'이체·카드 잠금/해제·잔액·거래 조회·서류 발급을 지원합니다.'} 실행 전 단계와 순서를 수정할 수 있습니다.</p>${btn('직접 단계 구성','work-new')}`);
  const d=workDraft;
  return panel(d.mode==='template'?'앞으로 사용할 양식 수정':d.id?'이번 실행만 수정':'업무 계획 구성',`<p class="muted">${d.mode==='template'?'이미 생성한 업무는 그대로 유지됩니다. 변경한 양식은 다음 실행부터 사용합니다.':'완료한 단계는 보존됩니다. 저장만으로 금융 업무를 실행하지 않습니다.'}</p><form data-form="work-editor"><label>업무 이름<input name="name" required maxlength="60" value="${esc(d.name)}"></label>${d.steps.map((s,i)=>`<fieldset class="work-editor-step" ${i<(d.frozen||0)?'disabled':''}><legend>${i+1}단계 ${i<(d.frozen||0)?'· 완료 보존':''}</legend><label>업무 종류<select name="kind-${i}" data-step-kind="${i}">${Object.entries(workKinds).filter(([value])=>businessKinds.includes(value)===(role==='business')).map(([value,label])=>`<option value="${value}" ${s.kind===value?'selected':''}>${label}</option>`).join('')}</select></label>${businessKinds.includes(s.kind)?businessWorkFields(s,i):s.kind==='transfer'?`<div class="form-grid"><label>받는 분<input name="recipient-${i}" required maxlength="40" value="${esc(s.recipient)}"></label><label>원화 금액<input name="amount-${i}" type="number" min="1" max="100000000" step="1" required value="${s.amount}"></label></div>`:s.kind==='card'?`<label>변경할 상태<select name="locked-${i}"><option value="true" ${s.locked?'selected':''}>잠금</option><option value="false" ${!s.locked?'selected':''}>잠금 해제</option></select></label>`:['transactions-document','transactions-query'].includes(s.kind)?`<label>조회 기간<select name="period-${i}">${Object.entries(periods).map(([value,label])=>`<option value="${value}" ${s.period===value?'selected':''}>${label}</option>`).join('')}</select></label>`:'<p>실행 시점의 잔액을 확인합니다.</p>'}${i>=(d.frozen||0)?`<div class="buttons">${i>(d.frozen||0)?btn('위로','work-up:'+i):''}${i<d.steps.length-1?btn('아래로','work-down:'+i):''}${d.steps.length>1?btn('단계 삭제','work-remove:'+i):''}</div>`:''}</fieldset>`).join('')}<div class="buttons">${d.steps.length<6?btn('단계 추가','work-add'):''}<button class="primary">${d.mode==='template'?'양식 변경 저장':d.id?'이번 업무 변경 저장':'업무 계획 저장'}</button>${btn('편집 닫기','work-editor-close')}</div></form>`);
}
function workPage() {
  const p=activeWork;
  const active=!p?'':panel(esc(p.name),row('진행 상태',`<span class="status-tag">${esc(p.status)}</span>`)+`<ol class="work-step-list">${p.steps.map((s,i)=>`<li><div class="section-heading"><h3>${workKinds[s.definition.kind]}</h3><span class="status-tag">${esc(s.status)}</span></div><p>${stepDescription(s.definition)}</p>${['transactions-document','transactions-query'].includes(s.definition.kind)?`<p class="muted">이번 실행의 조회 월: ${esc(s.resolvedMonth||'전체')} · 시작 시점 기준</p>`:''}${s.definition.kind==='settlement'?`<p class="muted">이번 실행에서 선택한 입금: ${esc(s.resolvedIds.join(' + ')||'없음')} · 이후 등록 입금은 자동 추가되지 않습니다.</p>`:''}${s.error?`<p class="step-error">${esc(s.error)}</p>`:''}${s.result?.id&&s.definition.kind==='transfer'?btn('이체확인증','receipt:'+s.result.id):''}${s.status==='완료'&&s.definition.kind.endsWith('-document')?btn('발급 문서 열기','work-document:'+i):''}${workQueryResult(s)}</li>`).join('')}</ol>`+
    (p.pendingPreview?`<div class="approval-card"><h3>${p.pendingPreview.index+1}단계 실행 전 확인</h3><p>${stepDescription(p.pendingPreview.definition)}</p>${p.pendingPreview.proposal.balance!==undefined?row('실행 후 잔액',won(p.pendingPreview.proposal.balance-p.pendingPreview.proposal.amount)):''}${p.pendingPreview.definition.kind==='settlement'?row('확정할 입금',esc(p.pendingPreview.proposal.ids.join(' + ')))+row('정산 금액',won(p.pendingPreview.proposal.total))+row('확정 후 미수금',won(p.pendingPreview.proposal.remaining)):''}${p.pendingPreview.definition.kind==='batch-settlement'?batchMatchRows(p.pendingPreview.proposal):''}${p.pendingPreview.proposal.noChange?'<p>이미 요청한 카드 상태입니다. 변경 없이 확인 결과를 기록합니다.</p>':''}<p class="muted">이 단계만 실행합니다. 이후 단계는 별도 확인이 필요합니다.</p>${btn('이 단계 확정','work-confirm:'+p.pendingPreview.id,true)}</div>`:'')+
    (!['완료','취소'].includes(p.status)?`<div class="buttons">${btn(p.pendingPreview?'새로 미리보기':'다음 단계 미리보기','work-preview:'+p.id,true)}${btn('이번 실행 수정','work-edit:'+p.id)}${btn('남은 단계 취소','work-cancel:'+p.id)}</div>`:'')+
    (p.status==='완료'?`<form data-form="template-save"><label>내 업무 양식 이름<input name="name" required maxlength="60" value="${esc(p.name)}"></label><button>완료한 업무를 양식으로 저장</button></form>`:'')+
    (p.changes.length?`<details><summary>이번 실행 수정 기록</summary>${p.changes.map(c=>`<p>${esc(c.action)} · ${date(c.at)}</p>`).join('')}</details>`:''));
  const list=workPlans.map(p=>`<div class="saved-work">${row(esc(p.name),esc(p.status))}<p>${p.steps.length}단계 · ${date(p.createdAt)}</p>${btn('열기·재개','work-open:'+p.id)}</div>`).join('');
  const templates=workTemplates.map(t=>`<div class="saved-work">${row(esc(t.name),'v'+t.revision)}<p>${t.steps.map(stepDescription).join(' → ')}</p><div class="buttons">${btn('새 실행 만들기','template-run:'+t.id,true)}${btn('앞으로 쓸 양식 수정','template-edit:'+t.id)}${btn('양식 삭제','template-delete:'+t.id)}</div></div>`).join('');
  return heading('내 업무')+active+workEditor()+`<div class="business-grid">${panel('저장한 업무',list||'<p class="muted">저장한 업무가 없습니다.</p>')}${panel('내 업무 양식',templates||'<p class="muted">완료한 업무를 양식으로 저장하면 다음에 다시 사용할 수 있습니다.</p>')}</div>`;
}
function workQueryResult(step){
  if(!step.result)return '';
  if(step.definition.kind==='settlement-report' && step.result.reports)return `<div class="query-result">${row('일괄 정산 합계',won(step.result.total))}
    ${step.result.reports.map(report=>row(esc(report.invoiceId),won(report.total)+' '+btn('청구서 보고서 보기','page:'+report.id))).join('')}
    <small>이 단계 완료 당시의 보고서 사본입니다.</small></div>`;
  if(step.definition.kind==='settlement-report')return `<div class="query-result">${row('확정 당시 정산 금액',won(step.result.total))}${row('확정 당시 잔여 미수금',won(step.result.remaining))}${btn('정산 원본·정정 확인','page:'+step.result.id)}<small>이 단계 완료 당시의 보고서 사본입니다.</small></div>`;
  if(!step.definition.kind.endsWith('-query'))return '';
  const r=step.result;
  if(step.definition.kind==='receivables-query')return `<div class="query-result">${row('조회 당시 미수금 합계',won(r.remaining))}${r.items.map(i=>row(esc(i.id)+' · '+esc(i.customer),won(i.remaining))).join('')}<small>${date(r.at)} · 기업 원장 v${r.version}</small></div>`;
  if(step.definition.kind==='balance-query')return `<div class="query-result">${row('조회 시점 잔액',won(r.balance))}<small>${date(r.at)} · 원장 v${r.version}</small></div>`;
  return `<div class="query-result">${row('조회 건수',r.total+'건')}${row('출금 / 복구',won(r.debitTotal)+' / '+won(r.creditTotal))}<details><summary>조회 당시 내역 ${r.transactions.length}건</summary>${r.transactions.map(t=>row(esc(t.name),`${t.direction==='credit'?'+':'−'}${won(t.amount)}`)).join('')}</details><small>${date(r.asOf)} · 원장 v${r.version}${r.nextOffset!==null?' · 최근 50건 표시':''}</small></div>`;
}
function personal() {
  if(page==='음성 전사')return transcriptionPage();
  if(page==='외화 계좌')return foreignExchangePage();
  if(page==='해외송금 초안' && remittanceDraft)return remittanceDraftPage();
  if(page==='고객 문의')return inquiriesPage();
  if(page==='맞춤 알림')return alertsPage();
  if(page==='거래 표시 관리')return transactionEditor();
  if(page==='예금 상품')return savingsPage();
  if(page==='정기 적금')return savingsPage(true);
  if(page==='금융 생활')return financialPage();
  if(page==='설정')return settingsPage();
  if(page==='내 업무')return workPage();
  if (page==='계좌') return heading('내 계좌')+panel(esc(state.preferences.accountAlias),row('가상 원화 잔액',won(state.balance)))+savingsAccounts()+panel('외화 계좌',btn('외화 계좌 보기','page:외화 계좌'))+ledgerPanel()+
    panel('서류 발급',btn('잔액증명서 발급','balance-statement')+
      '<form data-form="statement"><label>거래내역서 조회 월 (선택)<input type="month" name="month"></label><button>이체 거래내역서 발급</button></form>');
  if (page==='계좌 서류' && statement) {
    if (statement.kind==='term-deposit') return depositCertificate();
    const balance=statement.kind==='balance';
    const body=balance?row('발급 시점 잔액',won(statement.balance)):
      row('조회 기간',esc(statement.month||'전체 기간'))+row('이체 건수',statement.transfers.length+'건')+row('이체 합계',won(statement.total))+
      statement.transfers.map(item=>row(date(item.at)+' · '+esc(item.recipient),won(item.amount))).join('');
    return `<section class="receipt"><h1>${balance?'가상 잔액증명서':'가상 이체 거래내역서'}</h1><p>시연용 · 온결은행</p>
      ${row('계좌',esc(statement.account))}${row('발급 일시',date(statement.issuedAt))}${row('원장 버전','v'+esc(statement.version))}${body}
      <div class="buttons">${btn('계좌로 돌아가기','page:계좌')}${btn('인쇄·PDF 저장','print')}</div></section>`;
  }
  if (page==='이체') return transferPage();
  if (page==='카드') return cardPage();
  if (page==='전체') return heading('전체 메뉴')+panel('시연 업무',`<div class="buttons">${btn('알림함','page:알림함')}${btn('맞춤 알림','page:맞춤 알림')}${btn('고객 문의','page:고객 문의')}${btn('로컬 음성 전사','page:음성 전사')}${btn('내 업무·양식','page:내 업무')}${btn('설정','page:설정')}${btn('금융 생활','page:금융 생활')}${btn('예금 상품 비교','page:예금 상품')}${btn('외화 계좌·해외송금 초안','page:외화 계좌')}${btn('정기 적금 상품','page:정기 적금')}${btn('반복 이체','transfer-tab:recurring')}${btn('AI 작동 방식','page:AI 작동 방식')}</div>`);
  if (page==='알림함') return heading('알림함')+btn('맞춤 알림 설정','page:맞춤 알림')+panel('앱 알림',row('읽지 않은 알림',state.notifications.filter(n=>!n.readAt).length+'건')+btn('모두 읽음','notifications-read-all')+state.notifications.map(n=>`<article class="notification-item ${n.readAt?'is-read':''}"><p>${esc(n.text)}</p><div><small>${n.at?date(n.at):'기록 시각 미확인'} · ${n.readAt?'읽음':'읽지 않음'}</small>${!n.readAt?btn('읽음 표시','notification-read:'+n.id):''}</div></article>`).join('')+(!state.notifications.length?'<p class="muted">알림이 없습니다.</p>':''));
  if (page==='AI 작동 방식') return heading('AI 작동 방식')+panel('연결 상태',`<p>${esc(aiStatus?.reason)} · ${esc(aiStatus?.chatModel)} · 임베딩 ${esc(aiStatus?.embeddingModel)}</p><p>LangGraph · SQLite 저장 / Qdrant 로컬 검색</p>${btn('AI 연결 확인','ai-check')}`)+panel('관찰 가능한 처리 기록',state.messages.filter(m=>m.evidence||m.ai).map(m=>transferScopeChanges(m.filterChanges)+details(m.evidence)+aiDetails(m.ai)).join('')||'아직 조회 기록이 없습니다.')+panel('평가','검색과 로컬 기본 모델 검사는 검증 문서에 기록되어 있습니다.');
  if (page==='확인증' && receipt) return `<section class="receipt"><div class="document-seal">${icon('shield')} 온결은행 · 가상 금융 서비스</div><h1>가상 이체확인증</h1><p>시연용 · 온결은행</p>${row('받는 분',esc(receipt.recipient))}${row('가상 이체 금액',won(receipt.amount))}${row('이체 일시',date(receipt.at))}${row('은행 처리 상태',esc(receipt.status))}${row('수취인 확인',esc(receipt.recipientStatus))}<p class="document-id">거래 ID ${esc(receipt.id)}</p><div class="buttons">${btn('인쇄·PDF 저장','print')}${btn('이 거래에 문의','inquire:'+receipt.id)}</div></section>`;
  return personalHome();
}
function bankCard() {
  return `<div class="bank-card" aria-label="온결 가상 체크카드"><div class="bank-card-top"><strong>온결</strong><span>CHECK</span></div><div class="card-chip" aria-hidden="true"></div><p>가상 체크카드</p><div class="bank-card-bottom"><span>ONGYEOL</span><strong>${state.card?.lost?'분실 신고':state.locked?'잠금 상태':'이용 가능'}</strong></div></div>`;
}
const rate=bps=>(bps/100).toFixed(2)+'%';
function attachmentsHtml(items,canReplace=false){
  if(!items?.length)return '';
  const current=items.filter(item=>!item.replacedBy), old=items.filter(item=>item.replacedBy);
  const download=item=>`<div>${btn('자료 내려받기 · '+esc(item.filename),'attachment-download:'+item.id)}<small>${Math.ceil(item.size/1024)}KB · ${esc(item.mediaType)}</small></div>`;
  return `<div class="ticket-attachments"><strong>공유한 첨부 ${current.length}개</strong>${current.map(item=>download(item)+(canReplace?
    `<details><summary>첨부 변경 · ${esc(item.filename)}</summary><form data-form="attachment-replace" data-id="${esc(item.id)}">
      <label>수정 파일<input type="file" name="attachment" accept=".txt,.pdf,.png,.jpg,.jpeg" required></label>
      <label>변경 사유<input name="reason" required maxlength="240"></label><p>이전 파일은 이력에 남고 담당자가 문의를 다시 확인합니다.</p>
      <button>첨부 변경 저장</button></form></details>`:'')).join('')}
    ${old.length?`<details><summary>이전 첨부 ${old.length}개</summary>${old.map(download).join('')}</details>`:''}</div>`;
}
function voiceShareHtml(ticket){
  const share=ticket.voiceShare;
  if(!share)return '';
  const canSeek=ticketAudio?.id===ticket.id;
  return `<section class="voice-share"><h3>고객이 공유한 로컬 전사</h3>
    <p>${esc(share.filename)} · ${share.reviewedAt?'고객 검토 표시 · '+date(share.reviewedAt):'미검토 전사 초안'}</p>
    <p>녹음 시각 ${share.recordedAt?date(share.recordedAt):'미확인'} · 공유 ${date(share.sharedAt)}</p>
    ${share.reviewedAt&&['staff','admin'].includes(role)?btn('채팅에서 전사 근거 보기','voice-evidence-chat:'+ticket.id):''}
    ${share.includeOriginal?(canSeek?`<audio id="ticket-voice-player" controls preload="metadata" src="${esc(ticketAudio.url)}"></audio>`:btn('공유 원본 음성 열기','stt-ticket-audio:'+ticket.id)):'<p>선택 구간의 텍스트를 공유했습니다.</p>'}
    <ol>${share.segments.map((item,index)=>{
      const label=item.start.toFixed(2)+'–'+item.end.toFixed(2)+'초';
      return `<li>${canSeek?btn(label+' 이동','stt-ticket-seek:'+index):esc(label)}
      <p>${esc(item.text)}${item.edited?' <small>고객 편집</small>':''}</p></li>`;
    }).join('')}</ol></section>`;
}
function ticketEvidenceHtml(ticket,customer){
  const request=ticket.evidenceRequest;
  const pendingRequest=request?.status==='보완 대기';
  const message=request?`<p><strong>${esc(request.status)}</strong> · ${esc(request.text)}</p>`:'';
  if(customer){
    const form=pendingRequest?`<form data-form="ticket-evidence-submit" data-id="${esc(ticket.id)}" data-request-id="${esc(request.id)}">
      <label>보완 자료 파일<input type="file" name="attachment" accept=".txt,.pdf,.png,.jpg,.jpeg" required></label>
      <button>보완 자료 제출</button></form>`:'';
    return message+form;
  }
  const form=ticket.status==='접수'&&!pendingRequest?`<details><summary>자료 보완 요청</summary><form data-form="ticket-evidence-request" data-id="${esc(ticket.id)}">
    <label>필요한 자료<textarea name="request" maxlength="240" required></textarea></label>
    <button>고객에게 자료 요청</button></form></details>`:'';
  return message+form;
}
function inquiriesPage(){
  const list=state.tickets.map(t=>`<article class="inquiry-item">${row(esc(t.subject),`<span class="status-tag">${esc(t.status)}</span>`)}<p class="muted">${t.transferId?'선택한 이체를 공유한 문의':'일반 문의'} · ${date(t.at)}</p>${attachmentsHtml(t.attachments,true)}${voiceShareHtml(t)}${ticketEvidenceHtml(t,true)}${t.reply?`<div class="staff-reply"><strong>직원 답변</strong><p>${esc(t.reply)}</p></div>`:'<p class="muted">배정된 직원이 확인 후 답변을 남깁니다.</p>'}</article>`).join('');
  return heading('고객 문의')+panel('새 문의 접수',`<form data-form="new-ticket"><label>문의 내용<textarea name="subject" required maxlength="240" placeholder="확인할 내용을 입력해 주세요."></textarea></label><label>함께 공유할 이체 (선택)<select name="transferId"><option value="">거래 선택 없이 일반 문의</option>${state.transfers.map(t=>`<option value="${esc(t.id)}">${esc(t.recipient)} · ${won(t.amount)} · ${date(t.at)}</option>`).join('')}</select></label><label>함께 공유할 자료 (선택)<input type="file" name="attachments" multiple accept=".txt,.pdf,.png,.jpg,.jpeg"></label><p class="form-help">TXT(UTF-8)·PDF·PNG·JPG, 파일당 1MB 이하로 최대 3개를 공유합니다. 현재 담당 직원과 관리자에게 문의·선택 거래·첨부가 함께 전달됩니다.</p><button class="primary">문의와 선택 자료 접수</button></form>`)+panel('접수 내역',list||'<p class="muted">접수한 문의가 없습니다.</p>');
}
async function attachmentPayload(files){
  if(files.length>3)throw new Error('첨부는 최대 3개까지 선택해 주세요.');
  const types={txt:'text/plain',pdf:'application/pdf',png:'image/png',jpg:'image/jpeg',jpeg:'image/jpeg'};
  return Promise.all(files.map(async file=>{
    const mediaType=types[file.name.split('.').at(-1).toLowerCase()];
    if(!mediaType||file.size<1||file.size>1048576)throw new Error('TXT·PDF·PNG·JPG 파일을 한 개당 1MB 이하로 선택해 주세요.');
    const content=await readFileBase64(file);
    return {filename:file.name,mediaType,content};
  }));
}
function readFileBase64(file){
  return new Promise((resolve,reject)=>{
    const reader=new FileReader();
    reader.onload=()=>resolve(String(reader.result).split(',')[1]);
    reader.onerror=()=>reject(new Error('선택한 파일을 읽지 못했습니다.'));
    reader.readAsDataURL(file);
  });
}

function transcriptionPage(){
  const current=transcriptJobs.find(job=>job.id===transcriptId);
  const jobs=transcriptJobs.map(job=>row(esc(job.filename)+' · '+esc(job.status),btn('음성 기록 열기','stt-open:'+job.id))).join('');
  const detail=current?panel('음성 구간 검토',row('녹음 시각','미확인')+row('업로드 시각',date(current.uploadedAt))+
    row('작업 상태',esc(current.status))+(current.error?`<p class="step-error">${esc(current.error)}</p>`:'')+
    (transcriptAudio?`<audio id="stt-player" controls preload="metadata" src="${esc(transcriptAudio)}"></audio>`:'')+
    (current.engine?row('전사 엔진',esc(current.engine+' · '+current.model)):'')+
    (current.segments?.length?`<ol>${current.segments.map((segment,index)=>`<li>
      ${btn(segment.start.toFixed(2)+'–'+segment.end.toFixed(2)+'초 이동','stt-seek:'+index)}
      <p>${esc(segment.text)}</p></li>`).join('')}</ol>`:'')+
    (current.status==='실패'?btn('전사 다시 시도','stt-retry:'+current.id):'')+
    (current.status==='완료'?voiceShareForm(current):'')):'';
  return heading('로컬 음성 전사')+panel('전사할 음성 선택',
    `<form data-form="stt-create"><label>음성 파일<input name="audio" type="file" accept=".wav,audio/wav" required></label>
    <p class="form-help">16비트 PCM WAV, 60초 및 2MB 이하. 원본과 자동 전사 초안은 로컬 계정에 저장됩니다. 시간 구간과 내용은 원본을 듣고 확인하세요.</p>
    <button class="primary">로컬 전사 요청</button></form>`)+
    panel('내 음성 기록',btn('전사 상태 새로고침','stt-refresh')+(jobs||'<p>음성 기록이 없습니다.</p>'))+detail;
}
function voiceShareForm(job){
  return `<details><summary>선택한 전사 구간을 문의에 공유</summary>
    <form data-form="voice-ticket" data-id="${esc(job.id)}">
      <label>음성 문의 내용<textarea name="subject" maxlength="240" required></textarea></label>
      <p class="form-help">공유할 구간을 최대 12개 선택하세요. 선택한 문구를 편집할 수 있고, 원본 자동 전사는 내 음성 기록에 남습니다.</p>
      ${job.segments.map((segment,index)=>`<fieldset>
        <legend>구간 ${index+1} · ${segment.start.toFixed(2)}–${segment.end.toFixed(2)}초</legend>
        <label><input type="checkbox" name="segment" value="${index}"> 구간 ${index+1} 공유</label>
        <label>구간 ${index+1} 공유 문구<textarea name="segment-text-${index}" aria-label="구간 ${index+1} 공유 문구" maxlength="1000">${esc(segment.text)}</textarea></label>
      </fieldset>`).join('')}
      <label><input type="checkbox" name="includeOriginal"> 전체 원본 음성도 담당 직원과 관리자에게 공유</label>
      <label><input type="checkbox" name="reviewed"> 선택한 구간을 원본과 대조하여 검토함</label>
      <button class="primary">선택한 음성 자료로 문의 접수</button>
    </form></details>`;
}
function alertsPage(){
  if(!alertData)return heading('맞춤 알림');
  const d=editingAlert||{name:'잔액 확인',kind:'balance-below',threshold:100000,sourceKind:'all',enabled:true};
  const kinds={all:'모든 출금',transfer:'즉시·예약·반복 이체',card:'카드 승인',savings:'예금 가입'};
  const cards=alertData.rules.map(r=>`<article class="saved-work">${row(esc(r.name),r.enabled?'사용 중':'중지')}<p>${r.kind==='balance-below'?'입출금 잔액이 '+won(r.threshold)+' 이상에서 미만이 될 때':kinds[r.sourceKind]+' · 한 건 '+won(r.threshold)+' 이상'}</p><div class="buttons">${btn('조건 수정','alert-edit:'+r.id)}${btn(r.enabled?'알림 중지':'알림 켜기','alert-toggle:'+r.id)}${btn('알림 삭제','alert-delete:'+r.id)}</div></article>`).join('');
  return heading('맞춤 알림')+panel(d.id?'알림 조건 수정':'새 알림 조건',`<form data-form="alert"><label>알림 이름<input name="name" required maxlength="40" value="${esc(d.name)}"></label><label>알림 종류<select name="kind" id="alert-kind" aria-label="알림 종류"><option value="balance-below" ${d.kind==='balance-below'?'selected':''}>잔액이 기준 미만으로 내려갈 때</option><option value="large-outgoing" ${d.kind==='large-outgoing'?'selected':''}>한 번의 출금이 기준 이상일 때</option></select></label><label>기준 금액 (원)<input name="threshold" type="number" required min="1" max="100000000" step="1" value="${d.threshold}"></label>${d.kind==='large-outgoing'?`<label>적용할 출금<select name="sourceKind" aria-label="적용할 출금">${Object.entries(kinds).map(([value,label])=>`<option value="${value}" ${d.sourceKind===value?'selected':''}>${label}</option>`).join('')}</select></label>`:''}<label class="toggle-label"><input name="enabled" type="checkbox" ${d.enabled?'checked':''}> 알림 사용</label><p class="form-help">저장 이후 확정되는 가상 거래에 적용합니다. 잔액 알림은 기준 이상에서 미만으로 내려가는 순간에만 발생합니다. 앱 알림을 끄면 발생 이력만 보존합니다.</p><div class="buttons"><button class="primary">${d.id?'알림 조건 변경 저장':'알림 조건 저장'}</button>${editingAlert?btn('편집 닫기','alert-editor-close'):''}</div></form>`)+panel('저장한 맞춤 알림',cards||'<p class="muted">저장한 알림이 없습니다.</p>')+panel('최근 발생 이력',alertData.events.length?alertData.events.map(e=>`<article class="history-entry"><strong>${esc(e.name)}</strong><p>${esc(e.text)}</p><small>${date(e.at)} · ${e.noticeCreated?'앱 알림 생성':'앱 알림 꺼짐 · 발생 기록만 저장'}</small></article>`).join(''):'<p class="muted">알림 조건에 해당하는 새 거래가 없습니다.</p>');
}
function transactionEditor(){
  const t=transactionDetail;
  if(!t)return heading('거래 표시 관리')+btn('거래내역으로','page:계좌');
  return heading('거래 표시 관리')+panel('원본 거래',row('거래처·받는 분',esc(t.originalName))+row('금액',won(t.amount))+row('처리 상태',esc(t.status))+row('은행 기록 시각',date(t.at))+`<p class="muted">표시 이름과 카드 소비 분류만 수정합니다. 금액·받는 분·확인증의 원본 거래는 보존됩니다. 카드 승인과 취소에는 같은 표시를 적용합니다.</p>`)+panel('내가 정한 표시',`<form data-form="transaction-annotation"><label>표시 이름 (비우면 원본 사용)<input name="alias" maxlength="40" value="${esc(t.alias)}"></label>${t.kind==='card'?`<label>소비 분류<select name="category" aria-label="소비 분류"><option value="">원래 분류 (${cardCategories[t.originalCategory]})</option>${Object.entries(cardCategories).map(([value,label])=>`<option value="${value}" ${t.category===value&&t.category!==t.originalCategory?'selected':''}>${label}</option>`).join('')}</select></label>`:''}<button class="primary">거래 표시 저장</button></form>${btn('거래내역으로','page:계좌')}`)+(t.changes.length?panel('표시 변경 기록',`<details><summary>최근 ${t.changes.length}건</summary>${[...t.changes].reverse().map(c=>`<div class="history-entry">${row(date(c.at),esc(c.after.alias||'원본 이름'))}<p>${esc(cardCategories[c.after.category]||'원래 분류')}</p></div>`).join('')}</details>`):'');
}
function completionBonus(contract){
  return contract.completionBonusBps?row('만기 완납 우대','전 회차 납입 시 연 +'+rate(contract.completionBonusBps)+'p'):'';
}
function bonusInterestEstimate(record){
  return record.estimatedBaseInterest===undefined?'':row('전 회차 납입 기준 기본금리 이자',won(record.estimatedBaseInterest));
}
function savingsAccounts(){
  const d=state.savings;
  const rows=d.deposits.map(account=>{
    const installment=account.contract.kind==='installment';
    const history=installment?`<details><summary>월 납입 기록 ${account.payments.length}/${account.contract.months}회</summary>
      ${account.payments.map(payment=>row(esc(payment.date),esc(payment.status)+' · '+won(payment.amount))).join('')}</details>`:'';
    return `<article class="savings-account"><div class="section-heading"><h3>${esc(account.contract.name)}</h3><span class="status-tag">${esc(account.status)}</span></div>
      ${row('맡긴 원금',won(account.principal))}${installment?row('월 납입액',won(account.monthlyAmount)):''}
      ${row('모의 가입일 / 만기일',esc(account.openedDate)+' / '+esc(account.maturityDate))}
      ${row('가입 당시 연 금리',rate(account.contract.annualBps))}${completionBonus(account.contract)}${account.payout&&account.contract.completionBonusBps?row('실제 적용 연 금리',rate(account.payout.appliedBps)):''}
      ${account.status==='운용 중'?row(installment?'전 회차 납입 시 예상 이자':'만기 예상 이자',won(account.estimatedInterest))+btn('중도 해지 미리보기','savings-close-preview:'+account.id):row('지급 이자',won(account.payout.interest))+row('원금·이자 지급 합계',won(account.payout.payout))}
      ${history}<small class="muted">계좌 ID ${esc(account.id)} · 계약 v${account.contract.version}</small>
      <div class="buttons">${btn(installment?'적금 증명서 발급':'예금 증명서 발급','deposit-certificate:'+account.id)}</div></article>`;
  }).join('');
  return panel('나의 가상 예·적금',row('입출금과 예·적금 원금 합계',won(d.totalAssets))+row('운용 중인 예금 원금',won(d.termPrincipal))+row('운용 중인 적금 원금',won(d.installmentPrincipal))+(rows||`<div class="empty-state">${icon('account')}<p>가입한 가상 예금이 없습니다.</p><span>상품별 기간과 금리를 비교한 뒤 가입 내용을 확인할 수 있어요.</span></div>`)+`<div class="buttons">${btn('가상 예금 상품 비교','page:예금 상품')}</div>`)+(pending?.type==='savings-close'?savingsApproval():'');
}

const destinations={US:'미국',JP:'일본',DE:'독일',FR:'프랑스'};

function remittanceForm(name,fields={}){
  const options=state.foreignExchange.accounts.flatMap(account=>account.destinations.map(destination=>{
    const route=account.currency+':'+destination;
    return `<option value="${esc(route)}" ${fields.route===route?'selected':''}>${esc(account.currency+' · '+destinations[destination])}</option>`;
  })).join('');
  if(!options)return '<p>보유한 외화 계좌가 없습니다.</p>';
  return `<p class="muted">가상 받는 분 이름만 입력하세요. 은행 전송과 잔액 차감은 발생하지 않습니다.</p>
    <form data-form="${name}"><label>통화와 국가<select name="route" aria-label="통화와 국가">${options}</select></label>
    <label>받는 분 (가상 이름)<input name="recipient" required maxlength="40" value="${esc(fields.recipient)}"></label>
    <label>금액<input name="amount" required inputmode="decimal" maxlength="12" placeholder="예: 10.50" value="${esc(fields.amount)}"></label>
    <p class="muted">USD·EUR는 소수 둘째 자리까지, JPY는 정수로 입력하세요.</p>
    <label>송금 목적<select name="purpose" aria-label="송금 목적">${['생활비','학비','가상 거래대금','기타'].map(value=>`<option ${fields.purpose===value?'selected':''}>${value}</option>`).join('')}</select></label>
    <button class="primary">${name==='chat-remittance'?'초안 미리보기':'해외송금 초안 저장'}</button></form>`;
}
function chatRemittance(){
  if(pending?.type==='chat-remittance-form')return panel('가상 해외송금 초안 입력',remittanceForm('chat-remittance',pending.fields)+btn('초안 닫기','dismiss-preview'));
  if(pending?.type==='chat-remittance-preview'){
    const draft=pending;
    return panel('가상 해외송금 초안 확인',row('받는 분',esc(draft.recipient))+row('목적 국가',esc(destinations[draft.destination]))+
      row('외화 금액',foreignAmount(draft.amountMinor,draft.currency,draft.digits))+row('송금 목적',esc(draft.purpose))+
      '<p>가상 초안으로 저장합니다. 은행 전송과 잔액 차감은 발생하지 않습니다.</p>'+
      btn('채팅에서 초안 저장','remittance-draft-confirm',true)+btn('초안 내용 수정','chat-remittance-edit')+btn('초안 닫기','dismiss-preview'));
  }
  return '';
}
function foreignExchangePage(){
  const {accounts,drafts}=state.foreignExchange;

  return heading('외화 계좌')+panel('통화별 가상 잔액',accounts.length?
    accounts.map(account=>row(esc(account.currency),foreignAmount(account.balanceMinor,account.currency,account.digits))).join(''):
    '<p>보유한 외화 계좌가 없습니다.</p>')+
    (accounts.length?panel('해외송금 신청서 초안',remittanceForm('remittance-draft')):'')+
    panel('저장한 초안',drafts.length?drafts.map(d=>row(esc(d.recipient+' · '+destinations[d.destination]),foreignAmount(d.amountMinor,d.currency,d.digits)+' '+btn('초안 열기','remittance-draft:'+d.id))).join(''):'<p>저장한 초안이 없습니다.</p>');
}

function remittanceDraftPage(){
  const d=remittanceDraft;
  return `<section class="receipt"><h1>가상 해외송금 신청서 초안</h1><p>시연용 · 미전송</p>
    ${row('작성 일시',date(d.at))}${row('받는 분',esc(d.recipient))}${row('목적 국가',esc(destinations[d.destination]))}
    ${row('외화 금액',foreignAmount(d.amountMinor,d.currency,d.digits))}${row('송금 목적',esc(d.purpose))}
    ${btn('외화 계좌로 돌아가기','page:외화 계좌')}${btn('인쇄·PDF 저장','print')}</section>`;
}
function depositCertificate(){
  const d=statement;
  const installment=d.contract.kind==='installment';
  const payout=d.payout?row('모의 지급일',esc(d.payout.payoutDate))+row('지급 이자',won(d.payout.interest))+
    row('원금·이자 지급 합계',won(d.payout.payout))+(d.contract.completionBonusBps?row('실제 적용 연 금리',rate(d.payout.appliedBps)):''):row(installment?'전 회차 납입 시 예상 이자':'만기 예상 이자',won(d.estimatedInterest))+bonusInterestEstimate(d);
  return `<section class="receipt"><h1>가상 ${installment?'정기적금':'정기예금'} 증명서</h1><p>시연용 · 온결은행</p>
    ${row('가상 예금 계좌 ID',esc(d.depositId))}${row('상품',esc(d.contract.name))}
    ${row('발급 일시',date(d.issuedAt))}${row('모의 기준일',esc(d.asOf))}
    ${row(installment?'적금 상태':'예금 상태',esc(d.status))}${row(installment?'누적 납입 원금':'가입 원금',won(d.principal))}
    ${row('모의 가입일 / 만기일',esc(d.openedDate)+' / '+esc(d.maturityDate))}
    ${row('가입 당시 연 금리',rate(d.contract.annualBps))}${completionBonus(d.contract)}
    ${row('계약 버전 / 예금 기록 버전','v'+esc(d.contract.version)+' / v'+esc(d.revision))}${payout}
    <div class="buttons">${btn('계좌로 돌아가기','page:계좌')}${btn('인쇄·PDF 저장','print')}</div></section>`;
}
function savingsApproval(){
  const p=pending;
  if(!p||!['savings-open','savings-close'].includes(p.type))return '';
  const open=p.type==='savings-open';
  return panel(open?'예금 가입 내용을 확인해 주세요':'중도 해지 영향을 확인해 주세요',row('가상 상품',esc(p.contract?.name||p.name))+row(open&&p.contract.kind==='installment'?'월 납입액 (가입 시 첫 납입)':'원금',won(open?p.amount:p.principal))+(open?row('모의 만기일',esc(p.maturityDate))+row('가입 시 연 금리',rate(p.contract.annualBps))+completionBonus(p.contract)+bonusInterestEstimate(p)+row(p.contract.kind==='installment'?'전 회차 납입 시 예상 이자':'만기 예상 이자',won(p.estimatedInterest))+row('가입 후 입출금 잔액',won(p.balance-p.amount)):row('중도 해지 연 금리',rate(p.appliedBps))+row('경과 일수',p.days+'일')+row('지급 이자',won(p.interest))+row('원금·이자 지급 합계',won(p.payout))+row('지급 후 입출금 잔액',won(p.balance+p.payout)))+`<p class="form-help">${esc(p.convention)}${!open?' 중도 해지하면 가입 시 금리보다 낮은 중도 해지 금리를 적용합니다.':''}</p><div class="buttons">${btn(open?'가상 예금 가입 확정':'가상 예금 해지 확정',p.type+'-confirm',true)}${btn('미리보기 닫기','dismiss-preview')}</div>`);
}
function savingsPage(installment=false){
  const products=installment?state.savings.installmentProducts:state.savings.products;
  const convention=installment?state.savings.installmentConvention:state.savings.convention;
  return heading(installment?'가상 정기 적금':'가상 예금 상품')+`<div class="product-intro"><span class="status-tag">시연 상품 · 가상 금리</span><h2>목표에 맞는 기간으로<br>차곡차곡 모아보세요.</h2><p>${installment?'등록한 금액을 매달 납입하고 모의 만기에 원금과 이자를 돌려받습니다.':'가입금은 입출금계좌에서 옮기고, 모의 만기에 원금과 이자를 돌려받습니다.'}</p></div>`+(pending?.type==='savings-open'?savingsApproval():'')+`<div class="product-grid">${products.map(product=>panel(esc(product.name),`<p class="product-term">${product.months}개월 · 단리</p><strong class="product-rate">연 ${rate(product.annualBps)}</strong>${row(installment?'월 납입액':'가입 금액',won(product.minimum)+' ~ '+won(product.maximum))}${row('중도 해지 시', '연 '+rate(product.earlyBps))}${completionBonus(product)}<form data-form="savings-open" data-product="${esc(product.id)}"><label>${installment?'매달 납입할 금액 (원)':'가입할 금액 (원)'}<input name="amount" type="number" min="${product.minimum}" max="${product.maximum}" step="1" required placeholder="100000"></label><button class="primary">${esc(product.name)} 가입 미리보기</button></form>`)).join('')}</div><p class="form-help">${esc(convention)} 실제 금융상품의 금리나 가입 조건을 나타내지 않습니다.</p>`+savingsAccounts();
}
function settingsPage(){
  const p=state.preferences;
  return heading('설정')+panel('계좌 표시와 앱 알림',`<form data-form="preferences"><label>화면에 표시할 계좌 별칭<input name="accountAlias" required maxlength="40" value="${esc(p.accountAlias)}"></label><label class="toggle-label"><input name="notifications" type="checkbox" ${p.notifications?'checked':''}> 이후 가상 업무의 앱 알림 받기</label><p class="muted">별칭은 화면 표시에 사용합니다. 발급 문서의 계좌명과 원장은 유지됩니다. 알림을 꺼도 이미 저장된 알림은 남습니다.</p><button class="primary">설정 저장</button></form>`)+panel('시연 로그인 이력',btn('로그인 이력 조회','login-history')+(loginHistory?loginHistory.logins.map(e=>row(esc(e.result),date(e.at))).join('')+(loginHistory.olderOmitted?'<p class="muted">최근 50건을 표시합니다.</p>':''):'<p class="muted">현재 시연 계정의 성공한 로그인 시각을 조회할 수 있습니다.</p>'))+(p.changes?.length?panel('설정 변경 기록',`<details><summary>최근 ${p.changes.length}건</summary>${[...p.changes].reverse().map(c=>`<div class="history-entry">${row(date(c.at),c.after.notifications?'알림 켬':'알림 끔')}<p>${esc(c.before.accountAlias)} → ${esc(c.after.accountAlias)}</p></div>`).join('')}</details>`):'');
}
function financialPage(){
  const d=financialData;
  if(!d)return heading('금융 생활')+panel('조회',btn('금융 요약 조회','finance-refresh'));
  const p=d.projection,max=Math.max(1,...Object.values(d.categories).map(Math.abs));
  const categories=Object.entries(d.categories).map(([name,value])=>`<div class="finance-category">${row(cardCategories[name]||esc(name),won(value))}<div class="finance-bar"><span class="${value<0?'is-credit':''}" style="width:${Math.round(Math.abs(value)/max*100)}%"></span></div></div>`).join('');
  const events=p.events.map(e=>`<div class="forecast-entry">${row(esc(e.date)+' · '+esc(e.name),won(e.amount))}<p><span class="status-tag ${e.projectedStatus==='잔액 부족 예상'?'is-warning':''}">${esc(e.projectedStatus)}</span> ${e.kind==='savings-maturity'?'예금·적금 만기 입금':e.kind==='savings-installment'?e.occurrence+'회차 적금 납입':e.kind==='recurring'?e.occurrence+'회차 반복':'1회 예약'} · 처리 후 예상 ${won(e.balanceAfter)}</p></div>`).join('');
  return heading('금융 생활')+panel('조회 조건',`<form data-form="financial-summary"><div class="form-grid"><label>은행 기록 월<select name="period"><option value="this-month" ${financialFilters.period==='this-month'?'selected':''}>이번 달</option><option value="last-month" ${financialFilters.period==='last-month'?'selected':''}>지난달</option></select></label><label>모의 예정 기간<select name="horizon">${[7,30,90].map(v=>`<option value="${v}" ${v===financialFilters.horizon?'selected':''}>다음 ${v}일</option>`).join('')}</select></label></div><button>금융 요약 조회</button></form><p class="muted">${esc(d.month)} · ${esc(d.dateBasis)} · 기록 ${d.transactionCount}건</p>`)+`<div class="dashboard-metrics finance-metrics"><div><span>가상 이체 출금</span><strong>${won(d.transferOut)}</strong><small>소비와 구분한 이체 합계</small></div><div><span>카드 승인·취소 차액</span><strong>${won(d.cardNet)}</strong><small>승인 ${won(d.cardApproved)}</small></div><div><span>카드 취소 복구</span><strong>${won(d.cardRefunded)}</strong><small>해당 월에 복구한 금액</small></div></div><div class="business-grid">`+panel('카드 분류별 차액',categories||'<p class="muted">이 달에 기록된 가상 카드 내역이 없습니다.</p>')+panel('가상 가맹점별 차액',d.merchants.length?d.merchants.map(m=>row(esc(m.name),won(m.net))).join(''):'<p class="muted">가맹점 기록이 없습니다.</p>')+'</div>'+panel('등록한 계획의 예정 잔액',row('현재 가상 잔액',won(p.currentBalance))+row('다음 '+p.horizon+'일 후 예상',won(p.projectedBalance))+row('등록된 실행 대상',p.count+'건 · '+won(p.attemptedTotal))+row('실행 가능한 금액',won(p.payableTotal))+row('잔액 부족 예상',p.insufficientCount+'건')+`<p class="muted">모의 ${esc(p.clockDate)}~${esc(p.endDate)} · ${esc(p.assumption)}</p><details><summary>예정 회차 ${p.count}건 보기</summary>${events||'<p>이 기간에 등록된 계획이 없습니다.</p>'}${p.olderEventsOmitted?'<p class="muted">가까운 50건을 표시합니다. 합계에는 전체 대상이 포함됩니다.</p>':''}</details><div class="buttons">${btn('1회 예약 관리','transfer-tab:schedule')}${btn('반복 이체 관리','transfer-tab:recurring')}</div>`)+`<small class="muted">조회 시점 ${date(d.asOf)} · 원장 v${d.version} · 이체와 카드 내역만 반영</small>`;
}
const cardCategories={food:'식비',transport:'교통',shopping:'쇼핑',living:'생활',other:'기타'};
function cardPage(){
  const c=state.card;
  const status=c.lost?'분실 신고':state.locked?'잠금':'이용 가능';
  const controls=row('카드 상태',`<span class="status-tag">${status}</span>`)+row('재발급',esc(c.replacement))+
    (!c.lost?btn(state.locked?'잠금 해제 미리보기':'잠금 미리보기','card-preview')+btn('분실 신고 미리보기','card-lost-preview'):(c.replacement!=='신청 중'?btn('재발급 신청 미리보기','card-replacement-preview'):'<p class="muted">가상 재발급 신청을 접수했습니다. 관리자 시연 처리 후 새 카드의 잠금을 해제할 수 있습니다.</p>'))+
    (pending?.type==='card'?'<p>변경 후 '+(pending.locked?'잠금':'이용 가능')+'</p>'+btn('카드 상태 변경 확정','card-confirm',true):'');
  const limit=panel('이용 한도',row('하루 가상 한도',won(c.dailyLimit))+row('모의 날짜 이용 금액',won(c.todaySpent))+`<progress class="card-usage" max="${c.dailyLimit}" value="${c.todaySpent}" aria-label="모의 날짜 카드 한도 사용"></progress>`+row('남은 한도',won(c.todayRemaining))+`<p class="muted">${esc(c.clockDate)} 기준 · 취소하지 않은 승인 합계 · 모의 날짜가 바뀌면 하루 한도가 새로 적용됩니다.</p><form data-form="card-limit"><label>변경할 하루 한도 (원)<input name="dailyLimit" type="number" required min="1" max="10000000" step="1" value="${c.dailyLimit}"></label><button>한도 변경 미리보기</button></form>`);
  const payments=c.payments.length?c.payments.map(p=>`<div class="card-payment-entry">${row(esc(p.merchant),won(p.amount))}<p>${esc(p.mockDate)} · ${cardCategories[p.category]} · <strong>${esc(p.status)}</strong></p>${p.status==='승인 완료'?btn('결제 취소 미리보기','card-cancel-preview:'+p.id):`<small>취소 반영 ${date(p.cancelledAt)}</small>`}</div>`).join(''):'<div class="empty-state">'+icon('card')+'<p>가상 카드 이용 내역이 없습니다.</p><span>아래 결제 체험에서 승인과 취소를 확인할 수 있어요.</span></div>';
  const simulation=`<details class="card-demo"><summary>가상 결제 체험</summary><p class="muted">입출금계좌의 가상 잔액과 카드 한도에 반영됩니다.</p><form data-form="card-payment"><label>가상 가맹점<input name="merchant" required maxlength="40" placeholder="온결 카페"></label><label>결제할 금액 (원)<input name="amount" type="number" required min="1" max="100000000" step="1"></label><label>분류<select name="category">${Object.entries(cardCategories).map(([value,label])=>`<option value="${value}">${label}</option>`).join('')}</select></label><button>가상 결제 미리보기</button></form></details>`;
  return heading('카드')+`<div class="card-workspace">${bankCard()}<div>${panel('온결 체크',controls)}</div></div>`+cardOperationPreview()+`<div class="business-grid">${limit}${panel('카드 이용 내역',payments+(c.olderPaymentsOmitted?'<p class="muted">최근 100건을 표시합니다.</p>':'')+simulation)}</div>`+panel('카드 변경 기록',c.history.length?`<details><summary>최근 처리 ${c.history.length}건</summary>${c.history.map(e=>row(esc(e.action),date(e.at))).join('')}${c.olderHistoryOmitted?'<p>최근 50건을 표시합니다.</p>':''}</details>`:'<p class="muted">아직 변경한 기록이 없습니다.</p>');
}
function cardOperationPreview(){
  const p=pending;if(!p||!['card-limit','card-payment','card-cancel','card-lost','card-replacement'].includes(p.type))return '';
  const config={
    'card-limit':['한도 변경 확인',row('현재 한도',won(p.previousLimit))+row('변경할 한도',won(p.dailyLimit)),'카드 한도 변경 확정'],
    'card-payment':['가상 결제 확인',row('가맹점',esc(p.merchant))+row('금액',won(p.amount))+row('결제 후 잔액',won(p.balance-p.amount))+row('결제 후 남은 한도',won(p.remainingLimit)),'가상 결제 확정'],
    'card-cancel':['가상 결제 취소 확인',row('가맹점',esc(p.merchant))+row('취소 금액',won(p.amount))+row('취소 후 잔액',won(p.balance+p.amount)),'가상 결제 취소 확정'],
    'card-lost':['카드 분실 신고 확인','<p>가상 카드가 잠기고 결제가 차단됩니다. 재발급 후 새 카드의 잠금을 해제해야 합니다.</p>','카드 분실 신고 확정'],
    'card-replacement':['가상 카드 재발급 신청 확인','<p>분실 카드의 가상 재발급을 신청합니다. 관리자 시연 처리 후 발급 상태가 갱신됩니다.</p>','재발급 신청 확정']
  }[p.type];
  return panel(config[0],config[1]+btn(config[2],p.type+'-confirm',true));
}
function adminCards(){
  return panel('가상 카드 재발급 처리',state.cards.map(c=>row(c.customerId==='customer-1'?'개인 고객 1':'개인 고객 2',esc(c.replacement)+(c.lost?' · 분실 신고':''))).join('')+`<form data-form="card-reissue"><label>처리할 고객<select name="customerId">${state.cards.map(c=>`<option value="${c.customerId}">${c.customerId==='customer-1'?'개인 고객 1':'개인 고객 2'} · ${esc(c.replacement)}</option>`).join('')}</select></label><button>재발급 처리 미리보기</button></form>${pending?.type==='card-reissue'?`<div class="approval-card"><p>${pending.owner==='customer-1'?'개인 고객 1':'개인 고객 2'}의 가상 재발급을 완료합니다. 새 카드는 잠금 상태로 발급됩니다.</p>${btn('가상 재발급 처리 확정','card-reissue-confirm',true)}</div>`:''}`);
}
function favoriteStrip(){return `<section class="favorite-strip"><strong>자주 보내는 분</strong><div>${state.payees.length?state.payees.slice(0,3).map(p=>btn(esc(p.alias||p.name),'payee-use:'+p.id)).join(''):'<span class="muted">저장한 받는 분이 없습니다.</span>'}</div>${btn('받는 분 관리','transfer-tab:payees')}</section>`;}
function personalHome() {
  const month=new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Seoul',year:'numeric',month:'2-digit'});
  const thisMonth=month.format(new Date());
  const monthly=state.transfers.filter(t=>month.format(new Date(t.at))===thisMonth);
  const total=monthly.reduce((sum,t)=>sum+t.amount,0);
  const upcoming=[...state.schedules.filter(s=>s.status==='예약 중'),...(state.recurringPlans||[]).filter(p=>p.status==='진행 중')];
  const today=new Intl.DateTimeFormat('ko-KR',{timeZone:'Asia/Seoul',month:'long',day:'numeric',weekday:'long'}).format(new Date());
  const quick=(name,label,detail,action)=>`<button class="quick-service" data-action="${action}" aria-label="${label}"><span class="service-icon">${icon(name)}</span><span><strong>${label}</strong><small>${detail}</small></span></button>`;
  return heading('나의 금융')+`<div class="dashboard-top"><section class="asset-hero"><div class="asset-top"><span class="account-label">${icon('account')} <span class="account-name">${esc(state.preferences.accountAlias)}</span> <span>KRW</span></span><span class="asset-date">${esc(today)}</span></div><p class="balance-label">가상 원화 잔액</p><strong class="balance">${won(state.balance)}</strong><div class="asset-actions">${btn('가상 이체','page:이체',true)}${btn('계좌 상세','page:계좌')}</div><div class="asset-foot"><span>${icon('shield')} 확인 후 확정하는 가상 이체</span><span>대표 입출금계좌</span></div></section><section class="card-summary"><div class="section-heading"><h2>나의 카드</h2>${btn('카드 관리','page:카드')}</div>${bankCard()}</section></div>`+
    `<div class="quick-services">${quick('account','계좌 조회','잔액과 거래 내역','page:계좌')}${quick('calendar','이체 예약','예약과 반복 이체 관리','transfer-tab:schedule')}${quick('document','서류 발급','증명서와 확인증','page:계좌')}${quick('chat','고객 문의','접수와 답변 확인','page:고객 문의')}</div>`+
    `<div class="dashboard-metrics"><div><span>이번 달 이체</span><strong>${won(total)}</strong><small>${monthly.length}건의 가상 이체</small></div><div><span>이체 예약</span><strong>${upcoming.length}<em>건</em></strong><small>모의 ${state.day}일차 기준</small></div><div><span>나의 문의</span><strong>${state.tickets.length}<em>건</em></strong><small>답변 ${state.tickets.filter(t=>t.status==='답변 완료').length}건</small></div></div>`+
    favoriteStrip()+(state.savings.activePrincipal?panel('나의 예·적금 자산',row('입출금과 예·적금 원금 합계',won(state.savings.totalAssets))+row('운용 중인 예금 원금',won(state.savings.termPrincipal))+row('운용 중인 적금 원금',won(state.savings.installmentPrincipal))+btn('예금 계좌 확인','page:예금 상품')):`<section class="product-teaser"><div><span>가상 예금</span><h2>기간과 금리를 비교해 보세요</h2><p>모의 가입부터 만기 지급까지 체험할 수 있어요.</p></div>${btn('상품 비교','page:예금 상품')}</section>`)+`<div class="dashboard-bottom"><section><div class="section-heading"><h2>최근 거래</h2>${btn('전체 거래','page:계좌')}</div>${transactions()}</section><section><div class="section-heading"><h2>예정 업무</h2>${btn('예약 관리','transfer-tab:schedule')}</div>${upcoming.length?upcoming.slice(0,3).map(s=>row(esc(s.recipient)+' · '+(s.nextDate?esc(s.nextDate)+' 반복':'모의 '+s.day+'일차'),won(s.amount))).join(''):`<div class="upcoming-empty">${icon('calendar')}<strong>예약된 이체가 없습니다.</strong><p>미리 등록한 이체를 모의 시계로 관리할 수 있어요.</p></div>`}<div class="notice-preview">${icon('bell')}<div><strong>최근 알림</strong><p>${esc(state.notices[0]||'새로운 알림이 없습니다.')}</p></div></div></section></div>`;
}
function businessNavigation(){
  return `<div class="transfer-tabs business-tabs" aria-label="기업 업무 메뉴">${[['홈','입금 대조'],['내 업무','내 업무·양식'],['기록 등록','청구서·입금 등록']].map(([id,label])=>`<button type="button" data-action="page:${id}" aria-pressed="${page===id}">${label}</button>`).join('')}</div>`;
}
function businessRecordsPage(){
  const preview=pending&&['invoice','deposit'].includes(pending.type)?panel('등록 내용을 확인해 주세요',row('등록 종류',pending.type==='invoice'?'가상 청구서':'가상 입금')+row('대상',esc(pending.customer||pending.payer))+row('금액',won(pending.amount))+row('청구서 번호',esc(pending.invoiceId||pending.invoice||'번호 없음'))+row(pending.type==='invoice'?'입금 예정일':'입금일',esc(pending.due||pending.receivedDate))+remittanceAllocation(pending)+`<p class="muted">합성 업무 기록입니다. 실제 계좌 입출금은 발생하지 않습니다.</p>`+btn('등록 확정',pending.type+'-confirm',true)):'';
  return heading('기업 기록 등록')+`<p class="muted">청구서와 입금을 각각 등록한 뒤 입금 대조에서 확인합니다. 청구서 번호가 없는 입금도 기록할 수 있습니다.</p>`+preview+`<div class="business-grid">`+panel('청구서 등록',`<form data-form="invoice"><label>청구서 번호<input name="invoiceId" required maxlength="40" pattern="INV-[A-Z0-9][A-Z0-9-]{0,35}" placeholder="INV-205"></label><label>거래처<input name="customer" required maxlength="40"></label><label>청구 금액 (원)<input name="amount" required type="number" min="1" max="100000000" step="1"></label><label>입금 예정일<input name="due" type="date" required value="${esc(state.businessDate)}"></label><button class="primary">청구서 등록 미리보기</button></form>`)+panel('입금 등록',`<form data-form="deposit"><label>입금자<input name="payer" required maxlength="40"></label><label>입금 금액 (원)<input name="amount" required type="number" min="1" max="100000000" step="1"></label><label>입금의 청구서 번호 (선택)<input name="invoice" maxlength="100" placeholder="번호가 없으면 비워두세요" list="business-invoices"></label><label>입금일<input name="receivedDate" type="date" required max="${esc(state.businessDate)}" value="${esc(state.businessDate)}"></label><label>가상 송금 안내 (선택)<textarea name="remittanceAdvice" maxlength="1200" aria-label="가상 송금 안내 (선택)" placeholder="예: INV-205에 100,000원과 INV-206에 50,000원을 배분해 주세요."></textarea></label><details><summary>로컬 메일 파일에서 원문 가져오기</summary><label>송금 안내 EML 파일<input type="file" name="adviceMail" accept=".eml,message/rfc822"></label><button type="button" data-advice-mail>메일 본문 가져오기</button></details><details><summary>원문의 배분 항목 직접 입력</summary><button type="button" data-advice-candidates>원문에서 배분 후보 찾기</button><p data-advice-status role="status"></p><label>검토한 배분 항목<textarea name="reviewedAdviceLines" maxlength="1200" placeholder="INV-205: 100,000원&#10;INV-206: 50,000원"></textarea></label></details><button class="primary">입금 등록 미리보기</button></form><datalist id="business-invoices">${state.invoices.map(i=>`<option value="${esc(i.id)}">${esc(i.customer)}</option>`).join('')}</datalist>`)+`</div>`;
}
function settlementHistory(entries){
  if(!entries.length)return '<p>확정 기록이 없습니다.</p>';
  const groups=new Map();
  for(const entry of entries){
    const key=entry.batchId||entry.id;
    if(!groups.has(key))groups.set(key,[]);
    groups.get(key).push(entry);
  }
  const invoiceRow=entry=>row(esc(entry.invoiceId)+' · '+date(entry.at)+(entry.reversedBy?' · 정정됨':''),won(entry.total)+' '+btn('정산 보고서 보기','page:'+entry.id));
  return [...groups.values()].map(group=>{
    const batch=group[0].batchId;
    if(!batch)return invoiceRow(group[0]);
    const total=group.reduce((sum,entry)=>sum+entry.total,0);
    return `<div class="history-entry">${row('일괄 정산 · '+group.length+'건 · '+date(group[0].at),
      won(total)+' '+btn('일괄 정산 보고서 보기','page:'+batch))}
      ${group.map(invoiceRow).join('')}</div>`;
  }).join('');
}
function batchSettlementReport(entries){
  const first=entries[0], depositId=first.included[0].id;
  const deposit=state.deposits.find(item=>item.id===depositId);
  const originalTotal=entries.reduce((sum,item)=>sum+item.total,0);
  const activeTotal=entries.reduce((sum,item)=>item.reversedBy?sum:sum+item.total,0);
  return `<section class="receipt"><h1>가상 일괄 정산 보고서</h1><p>시연용 · 온결은행 · ${date(first.at)}</p>
    ${row('일괄 정산 ID',esc(first.batchId))}${row('대상 입금',esc(depositId))}
    ${row('확정 전 미배분 잔액',won(originalTotal+first.batchCarryover))}
    ${row('최초 배분 합계',won(originalTotal))}${row('확정 당시 이월액',won(first.batchCarryover))}
    ${row('현재 유지된 배분 합계',won(activeTotal))}
    ${deposit?row('현재 입금 미배분 잔액',won(deposit.available)):''}
    ${remittanceSource(first.adviceBasis?.text,first.adviceBasis?.reviewedAdviceLines)}
    <h2>청구서별 배분</h2>${entries.map(item=>row(esc(item.invoiceId)+' · '+(item.reversedBy?'정정됨':'확정 유지'),
      won(item.total)+' '+btn('청구서 보고서 보기','page:'+item.id)+(item.reversedBy?' '+btn('정정 보고서 보기','page:'+item.reversedBy):''))).join('')}
    <div class="buttons">${btn('정산 목록','page:홈')}${btn('인쇄·PDF 저장','print')}</div></section>`;
}
function business() {
  if(page==='내 업무')return businessNavigation()+workPage();
  if(page==='기록 등록')return businessNavigation()+businessRecordsPage();
  const batch=state.settlements.filter(entry=>entry.batchId===page);
  if(batch.length)return batchSettlementReport(batch);
  const correction=state.corrections?.find(c=>c.id===page);
  if(correction)return `<section class="receipt"><div class="document-seal">${icon('shield')} 온결은행 · 가상 정산 기록</div><h1>가상 정산 정정 보고서</h1><p>${date(correction.at)} · 시연용</p>${row('정정 ID',esc(correction.id))}${row('연결된 원본 정산',esc(correction.settlementId))}${row('정정 사유',esc(correction.reason))}${row('정산 취소 금액',won(correction.amount))}${row('정정 전 미수금',won(correction.previousDue))}${row('정정 후 미수금',won(correction.remaining))}<h2>다시 검토할 입금</h2>${correction.included.map(d=>row(esc(d.id),won(d.amount))).join('')}<p class="muted">원본 보고서의 당시 합계는 보존합니다. 이 정정은 기업 내부 대조 확정을 되돌리며 실제 입출금이나 환불을 실행하지 않습니다.</p><div class="buttons">${btn('원본 보고서','page:'+correction.settlementId)}${btn('정산 목록','page:홈')}${btn('인쇄·PDF 저장','print')}</div></section>`;
  const report=state.settlements?.find(entry=>entry.id===page);
  if (report) {
    const list=items=>items.length?items.map(item=>row(esc(item.id)+(item.reason?' · '+esc(item.reason):''),won(item.amount))).join(''):'<p>입금 없음</p>';
    return `<section class="receipt"><h1>가상 정산 보고서</h1><p>시연용 · 온결은행 · ${date(report.at)}</p><p>정산 ID ${esc(report.id)}</p>
      ${row('청구서 '+esc(report.invoiceId)+' · '+esc(report.customer),won(report.invoiceAmount))}
      ${report.batchId?row('일괄 정산 ID',esc(report.batchId))+row('일괄 확정 후 이월액',won(report.batchCarryover)):''}
      ${row('확정 전 미수금',won(report.previousDue))}${row('이번 정산 금액',won(report.total))}
      ${row('확정 후 미수금',won(report.remaining))}${row('입금 예정일',esc(report.due))}${reconciliationBasis(report.ruleBasis)}${remittanceSource(report.adviceBasis?.text,report.adviceBasis?.reviewedAdviceLines)}${report.overrideReason?row('수동 대조 사유',esc(report.overrideReason)):''}
      ${report.reversedBy?`<div class="approval-card"><strong>정정된 확정 기록</strong><p>위 합계는 원본 발급 당시 값입니다. 이후 정정 보고서에서 미수금 변경을 확인하세요.</p>${btn('정정 보고서 보기','page:'+report.reversedBy)}</div>`:''}
      <h2>포함 입금</h2>${list(report.included)}${!report.batchId&&report.carryover?.length?`<h2>확정 당시 이월 잔액</h2>${list(report.carryover)}`:''}<h2>제외 입금</h2>${list(report.excluded)}
      ${!report.reversedBy?`<form data-form="settlement-correction" data-id="${esc(report.id)}"><label>이 확정을 정정할 사유<input name="reason" required maxlength="240" placeholder="예: 다른 청구서와 대조한 합성 입금"></label><button>정산 정정 미리보기</button></form>`:''}
      ${pending?.type==='settlement-correction'&&pending.settlementId===report.id?`<div class="approval-card"><h2>정정 후 영향을 확인해 주세요</h2>${row('정산 취소 금액',won(pending.amount))}${row('현재 미수금',won(pending.beforeDue))}${row('정정 후 미수금',won(pending.afterDue))}${row('사유',esc(pending.reason))}<p>선택 정산에서 배분한 금액만 미배분 잔액으로 돌아갑니다. 다른 배분과 원본 기록은 보존합니다.</p>${btn('정산 정정 확정','settlement-correction-confirm',true)}</div>`:''}
      <div class="buttons">${report.batchId?btn('일괄 정산 보고서 보기','page:'+report.batchId):''}${btn('정산 목록','page:홈')}${btn('인쇄·PDF 저장','print')}</div></section>`;
  }
  const invoice=state.invoices.find(i=>i.id===selectedInvoiceId)||state.invoices[0];
  selectedInvoiceId=invoice.id;
  const outstanding=state.invoices.reduce((sum,i)=>sum+i.amount-i.paid,0);
  return heading('기업 입금 대조')+businessNavigation()+`<div class="dashboard-metrics finance-metrics"><div><span>현재 미수금</span><strong>${won(outstanding)}</strong><small>전체 청구서 ${state.invoices.length}건 합계</small></div><div><span>미처리 입금</span><strong>${state.deposits.filter(d=>!d.matched).length}<em>건</em></strong><small>담당자 확인 대기</small></div><div><span>확정 기록</span><strong>${state.settlements.length}<em>건</em></strong><small>정정 ${state.corrections?.length||0}건 포함 · 원본 보존</small></div></div><div class="business-grid">`+
    panel('미수금과 자금 일정',state.invoices.map(i=>row(esc(i.customer)+' · '+esc(i.id),won(i.amount-i.paid))+`<p class="muted">입금 예정일 ${esc(i.due)} · <span class="status-tag">${i.paid===i.amount?'정산 완료':'입금 확인 필요'}</span></p>`).join(''))+
    carryoverCandidates()+
    panel('입금 목록',`<form data-form="match"><label>정산할 청구서<select name="invoiceId" id="match-invoice">${invoiceOptions(invoice.id)}</select></label>${state.deposits.map(d=>{
      const candidate=state.ruleRecommendations?.find(r=>r.id===d.id);
      const available=d.available??(d.matched?0:d.amount);
      const amountInput=available?`<label>${esc(d.id)} 배분 금액 (선택)<input type="number" inputmode="numeric" name="amount:${esc(d.id)}" min="1" max="${available}" step="1" placeholder="미배분 잔액 전액"></label>`:'';
      return `<label class="row"><span><input type="checkbox" name="ids" value="${esc(d.id)}" ${available?'':'disabled'}> ${esc(d.id)} · ${won(d.amount)}</span><span>${!available?'확정 완료':candidate?'규칙 후보':'미처리'}</span></label><p class="candidate-reason">${esc(d.payer||'기존 합성 입금')} · 번호 ${esc(d.invoice||'없음')}${d.receivedDate?' · '+esc(d.receivedDate):' · 입금일 미기록'}${candidate?' · '+esc(candidate.reason):''}${available>0 && available<d.amount?' · 미배분 '+won(available):''}</p>${amountInput}`;
    }).join('')}<label>번호 누락·불일치 수동 대조 사유 (해당 시)<input name="overrideReason" maxlength="240" placeholder="예: 계약서와 입금자를 대조한 근거"></label><p class="muted">선택한 입금의 배분 금액을 비우면 미배분 잔액 전액을 사용합니다. 남은 금액은 이후 정산에 사용할 수 있습니다.</p><button class="primary">선택 입금 미리보기</button></form>`)+
    (pending?.type==='match'?panel('정산 영향',row('대상 청구서',esc(pending.invoiceId)+' · '+esc(pending.customer))+row(esc(pending.ids.join(' + ')),won(pending.total))+
      (pending.allocations??[]).filter(item=>item.amount<item.available).map(item=>row(esc(item.id)+' · '+won(item.amount)+' 배분',won(item.available-item.amount)+' 이월')).join('')+
      row('확정 후 미수금',won(pending.remaining))+row('자금 일정 '+esc(pending.due),pending.remaining?'잔여 입금 예정':'이 일정 정산 완료')+(pending.overrideReason?row('수동 대조 사유',esc(pending.overrideReason)):'')+reconciliationBasis(pending.ruleBasis)+btn('담당자 정산 확정','match-confirm',true)):'')+
    batchMatchPanel()+
    panel('확정 기록',settlementHistory(state.settlements))+
    reconciliationRules()+panel('정정 이력',state.corrections?.length?state.corrections.map(c=>row(esc(c.reason),won(c.amount)+' '+btn('정정 보고서 보기','page:'+c.id))).join(''):'<p class="muted">정정한 확정이 없습니다.</p>')+'</div>';
}

function batchMatchPanel(){
  const invoices=state.invoices.filter(invoice=>invoice.paid<invoice.amount);
  const deposits=state.deposits.filter(deposit=>deposit.available>0);
  if (invoices.length<2 || !deposits.length) return '';
  const fields=batchTargetFields(invoices,'batch:');
  const suggested=deposits.filter(deposit=>deposit.remittanceAdvice&&!deposit.allocations?.length);
  const suggestions=suggested.map(deposit=>row(esc(deposit.id)+' · '+esc(deposit.payer),btn('송금 안내로 배분 미리보기','advice-match-preview:'+deposit.id))).join('');
  const approval=pending?.type==='batch-match'?panel('일괄 정산 영향',
    batchMatchRows(pending)+btn('일괄 정산 확정','batch-match-confirm',true)):'';
  return panel('여러 청구서 일괄 정산',
    suggestions+`<details ${approval?'open':''}><summary>입금 한 건을 여러 청구서에 배분</summary>
    <form data-form="batch-match"><label>일괄 배분할 입금<select name="depositId">
    ${deposits.map(deposit=>`<option value="${esc(deposit.id)}">${esc(deposit.id)} · ${won(deposit.available)} 미배분</option>`).join('')}
    </select></label><p class="muted">청구서 2~10개의 배분액을 입력하세요.</p>${fields}
    <label>일괄 수동 대조 사유 (번호 누락·불일치 시)<input name="overrideReason" maxlength="240"></label>
    <button>일괄 정산 미리보기</button></form>${approval}</details>`);
}

function batchTargetFields(invoices,prefix,targets=[]){
  return invoices.map(invoice=>`<label>${esc(invoice.id)} 배분액 (원)
    <input type="number" min="1" max="100000000" step="1" name="${prefix}${esc(invoice.id)}"
      value="${targets.find(item=>item.invoiceId===invoice.id)?.amount??''}">
  </label>`).join('');
}

function batchTargets(data,prefix){
  return [...data.entries()].filter(([key,value])=>key.startsWith(prefix)&&value)
    .map(([key,value])=>({invoiceId:key.slice(prefix.length),amount:Number(value)}));
}

function remittanceAllocation(preview) {
  const targets=preview.adviceTargets?.map(item=>row(esc(item.invoiceId),won(item.amount))).join('')||'';
  return targets+remittanceSource(preview.remittanceAdvice,preview.reviewedAdviceLines);
}

function remittanceSource(text,reviewedLines){
  return text?`<details><summary>가상 송금 안내 원문</summary><p>${esc(text).replace(/\r?\n/g,'<br>')}</p>${reviewedLines?`<p><strong>직접 입력한 배분 항목</strong><br>${esc(reviewedLines).replace(/\r?\n/g,'<br>')}</p>`:''}</details>`:'';
}
function batchMatchRows(proposal){
  return row('대상 입금',esc(proposal.depositId))+
    proposal.matches.map(match=>row(esc(match.invoiceId)+' · 미수금 '+won(match.remaining),won(match.total)+' 배분')).join('')+
    remittanceSource(proposal.adviceBasis?.text,proposal.adviceBasis?.reviewedAdviceLines)+row('전체 배분액',won(proposal.total))+row('일괄 확정 후 이월액',won(proposal.carryover))+
    (proposal.matches[0].overrideReason?row('수동 대조 사유',esc(proposal.matches[0].overrideReason)):'');
}

function reconciliationGuide(doc){
  return doc?`<details><summary>정산 근거 문서 보기</summary><p>${esc(doc.title)} · ${esc(doc.article)} · v${esc(doc.version)} · ${esc(doc.id)}</p><p>${esc(doc.text)}</p></details>`:'';
}
function reconciliationBasis(basis){
  return basis?row('정산 추천 조건',esc(basis.condition)+' · 규칙 v'+esc(basis.revision))+reconciliationGuide(basis.document):'';
}
function carryoverCandidates(){
  if(!['carryover','payer-carryover'].includes(state.ruleDetails?.amountMode) || !state.ruleDetails.enabled)return '';
  const candidates=state.ruleRecommendations??[];
  const invoices=[...new Set(candidates.map(candidate=>candidate.invoiceId))];
  return panel('초과금 이월 후보',reconciliationGuide(state.ruleGuide)+(invoices.length?invoices.map(id=>
    `<div class="history-entry"><strong>${esc(id)}</strong>
    ${candidates.filter(candidate=>candidate.invoiceId===id).map(item=>row(esc(item.id),won(item.amount)+' 배분 · '+won(item.carryover)+' 이월')).join('')}
    ${btn('추천 정산 미리보기','rule-match-preview:'+id)}</div>`).join(''):'<p>현재 적용할 후보가 없습니다.</p>'));
}

const ruleModes={exact:'미수금과 합계가 일치할 때만',partial:'미수금 이하 부분 입금도 허용',carryover:'미수금까지만 배분하고 초과금 이월','payer-carryover':'입금자명도 일치할 때만 배분하고 초과금 이월'};

function reconciliationRules(){
  const d=state.ruleDetails;
  return panel('정산 규칙',row('현재 규칙',`${d.enabled?'사용 중':'사용 안 함'} · v${d.revision}`)+`<form data-form="rule"><label>시험할 요청<input required name="text" maxlength="240" value="메일 청구서 번호와 입금 합계가 맞을 때만 후보로 올려줘"></label><label>합계 판정<select name="amountMode">${Object.entries(ruleModes).map(([value,label])=>`<option value="${value}" ${d.amountMode===value?"selected":""}>${label}</option>`).join("")}</select></label><p class="muted">청구서 번호 일치는 항상 필요합니다. 규칙은 후보를 추천하며 정산은 담당자가 확정합니다.</p><button>합성 사례로 규칙 시험</button></form>${rule?`<div class="rule-trial"><h3>시험한 조건</h3><p>${esc(rule.condition)}</p>${reconciliationGuide(rule.document)}<p>${esc(rule.candidate)}</p><p><strong>과거 반례</strong> ${esc(rule.counterexample)}</p><details><summary>합성 사례 ${rule.testCases.length}건의 판정</summary>${rule.testCases.map(c=>row(esc(c.id)+' · '+esc(c.label),`${c.candidate?'후보':'제외'}${c.changed?' · 조건 변경으로 달라짐':''}`)).join('')}</details>${btn('이 규칙 승인','rule-approve',true)}</div>`:''}${d.enabled?btn('규칙 사용 중지 미리보기','rule-disable-preview'):''}${pending?.type==='rule-disable'?`<div class="approval-card"><p>후보 추천을 중지합니다. 확정된 정산은 유지합니다.</p>${btn('규칙 사용 중지 확정','rule-disable-confirm',true)}</div>`:''}${state.ruleHistory.length?`<details><summary>규칙 변경 이력</summary>${state.ruleHistory.map(h=>`<div class="history-entry">${row(esc(h.action),'v'+h.after.revision)}<p>${date(h.at)} · ${esc(h.by)}</p><p>${esc(ruleModes[h.before.amountMode])} → ${esc(ruleModes[h.after.amountMode])} · ${h.after.enabled?'사용':'중지'}</p></div>`).join('')}</details>`:''}`);
}
function policyManagement(){
  const options=state.publicPolicies.map(doc=>`<option value="${esc(doc.id)}">${esc(doc.title)} · ${esc(doc.article)} · v${esc(doc.version)}</option>`).join('');
  const preview=pending?.type==='policy-publish'?pending:null;
  const schedule=state.scheduledPolicies?.length?`<details><summary>적용 예정 개정</summary>${state.scheduledPolicies.map(item=>row(esc(item.id),esc(item.effective)+' · '+esc(item.reason))).join('')}</details>`:'';
  return panel('공개 가상 문서 개정',`<form data-form="policy-publish">
    <label>개정할 문서<select name="id" required><option value="">문서 선택</option>${options}</select></label>
    <label>개정한 전체 문구<textarea name="text" required maxlength="4000"></textarea></label>
    <label>개정 사유<input name="reason" required maxlength="300"></label>
    <label>적용일 (비우면 오늘)<input name="effective" type="date"></label>
    <button>문서 개정 미리보기</button>
  </form>${schedule}${preview?`<div class="approval-card">${row('버전 변경',esc(preview.previous.id)+' → '+esc(preview.update.id))}
    ${row('적용일',esc(preview.update.effective))}${row(preview.scheduled?'현재 예상 정정 안내':'정정 안내 대상',preview.affectedCount+'건')}
    <p><strong>기존 문구</strong> ${esc(preview.previous.text)}</p><p><strong>개정 문구</strong> ${esc(preview.update.text)}</p>
    <p><strong>개정 사유</strong> ${esc(preview.update.reason)}</p>
    ${btn('문서 개정 확정','policy-publish-confirm',true)}${btn('미리보기 닫기','dismiss-preview')}
  </div>`:''}`);
}
function staff() {
  const admin=role==='admin';
  const tickets=state.tickets.map(t=>{
    const assignment=admin && t.status==='접수'?`<form data-form="assignment" data-id="${esc(t.id)}"><label>배정 직원<select name="assignee" aria-label="배정 직원"><option value="">미배정</option>${state.staff.map(user=>`<option value="${esc(user.id)}" ${t.assignee===user.id?'selected':''}>${esc(user.name)}</option>`).join('')}</select></label><button>문의 배정 저장</button></form>`:'';
    const reviews=t.reviews?.length?`<details><summary>심사 기록</summary>${t.reviews.map(item=>`<p>${esc(item.action)} · ${esc(item.by)} · ${date(item.at)}${item.action==='배정'?' · '+esc(item.from||'미배정')+' → '+esc(item.to||'미배정'):''}${item.reason?' · '+esc(item.reason):''}</p>`).join('')}</details>`:'';
    return panel(esc(t.subject),row('문의 상태',esc(t.status))+row('담당 직원',esc(t.assignee||'미배정'))+assignment+
      (t.transfer?row('이체 '+esc(t.transfer.recipient),won(t.transfer.amount)):'')+
      attachmentsHtml(t.attachments)+voiceShareHtml(t)+ticketEvidenceHtml(t,false)+t.evidence.map(e=>`<p><strong>${esc(e.source)}</strong> · ${esc(e.detail)}</p>`).join('')+reviews+
      (t.reply?`<p>${esc(t.reply)}</p>`:`<form data-form="reply" data-id="${esc(t.id)}" data-revision="${t.attachmentRevision??0}">
      ${btn('상담 답변 초안 만들기','support-draft')}<div class="support-draft"></div>
      ${t.evidenceRequest?.status==='보완 대기'?'<p>답변을 확정하면 열려 있는 보완 요청이 종료됩니다.</p>':''}
      <label>고객 채팅에 보낼 답변<textarea required maxlength="1000" name="reply"></textarea></label><button class="primary">답변 확정</button></form>`));
  }).join('');
  return heading(admin?'시연 데이터 관리':'고객 문의 검토')+`<div class="dashboard-metrics"><div><span>${admin?'전체 접수 문의':'배정된 문의'}</span><strong>${state.tickets.length}<em>건</em></strong><small>현재 계정 조회 범위</small></div><div><span>답변 대기</span><strong>${state.tickets.filter(t=>t.status==='접수').length}<em>건</em></strong><small>근거 검토 필요</small></div><div><span>답변 완료</span><strong>${state.tickets.filter(t=>t.status==='답변 완료').length}<em>건</em></strong><small>고객에게 전달</small></div></div>`+(admin?panel('개인 고객 1 · 지연 거래',state.delayed?'<p>가상 월세 거래가 반영되었습니다.</p>':btn('지연 월세 거래 반영','delay',true))+panel('예약 이체 모의 시계',`<p>모의 ${state.day}일차 · ${esc(state.clockDate)}</p><form data-form="clock"><label>진행할 일수<input name="days" type="number" required min="1" max="365" value="1"></label><button>모의 시계 진행</button></form>`):'')+
    (admin?policyManagement()+adminCards():'')+(tickets||panel('접수 문의','<p>배정된 접수 문의가 없습니다.</p>'));
}
function render() {
  main.innerHTML=page==='AI 평가'?aiEvaluationPage():role==='personal'?personal():role==='business'?business():staff();
  if(completionNotice&&completionNotice.page===page){const c=completionNotice;main.firstElementChild?.insertAdjacentHTML('afterend',`<section class="completion-notice" role="status"><span>${icon('shield')}</span><div><h2>${esc(c.title)}</h2><p>${esc(c.detail)}</p>${c.action?btn(c.label,c.action):''}</div><button type="button" data-action="completion-dismiss" aria-label="완료 결과 닫기">${icon('close')}</button></section>`);}
  if(role==='personal'){
    main.insertAdjacentHTML('beforeend',`<datalist id="payee-list">${state.payees.map(p=>`<option value="${esc(p.name)}">${esc(p.alias||p.name)}</option>`).join('')}</datalist>`);
    main.querySelectorAll('input[name="recipient"],input[name^="recipient-"]').forEach(input=>input.setAttribute('list','payee-list'));
    const instant=main.querySelector('form[data-form="transfer"] input[name="recipient"]');if(instant&&selectedPayee)instant.value=selectedPayee;
  }
  const navIcons={홈:'home',계좌:'account',이체:'transfer',카드:'card',전체:'all'};
  nav.innerHTML=(role==='personal'?Object.entries(navIcons).map(([item,name])=>navButton(item,name,'page:'+item,page===item)).join(''):`<span class="workspace-title">${role==='business'?'기업 업무 · 입금과 정산':role==='admin'?'관리자 업무 · 시연 운영':'직원 업무 · 상담과 심사'}</span>`)+`<button class="ai-nav ${chatOpen?'is-open':''}" data-action="chat-toggle">${icon('chat')}<span>AI 챗봇</span></button>`;
  const topnav=document.querySelector('#topnav');
  if (topnav) topnav.innerHTML=[['personal','개인뱅킹'],['business','기업뱅킹'],['staff','직원 업무']].map(([value,label])=>`<button data-action="bank-role:${value}" class="${role===value?'is-active':''}">${label}</button>`).join('');
  const prompts={personal:'지난달 월세 찾아줘',business:'미처리 중 10만 원 이상',staff:'접수 문의',admin:'지연 거래 상태'};
  const aiPrompts={personal:'홍길동에게 5만 원 보내줘',business:'D-101 D-102 정산 미리보기',staff:'배정된 접수 문의 보여줘',admin:'접수 문의 보여줘'};
  const welcome=`<div class="chat-welcome"><span class="assistant-symbol">${icon('chat')}</span><h3>어떤 업무를 도와드릴까요?</h3><p>계좌 조회와 약관 확인부터<br>가상 이체의 확인까지 도와드려요.</p><div class="prompt-list">${chatSuggestions().map(([label],index)=>btn(label,'prompt:'+index)).join('')}</div></div>`;
  chat.innerHTML=chatOpen?`<div class="panel chat-panel"><div class="chat-heading"><span class="assistant-symbol">${icon('chat')}</span><div><h2 id="chat-title">온결 AI</h2><p>${aiMode==='local'?'내 PC에서 처리하는 금융 도우미':'가상 업무를 돕는 금융 도우미'}</p></div><button class="close-chat" data-action="chat-close" aria-label="채팅 닫기">${icon('close')}</button></div><details class="chat-settings"><summary>응답 방식 · ${aiMode==='local'?'로컬 AI':'규칙 기반'}</summary><label>응답 방식<select id="ai-mode" aria-label="응답 방식"><option value="rules" ${aiMode==='rules'?'selected':''}>규칙 기반</option><option value="local" ${aiMode==='local'?'selected':''}>로컬 AI</option></select></label><small>${esc(aiStatus?.reason)}${aiStatus?.ready?' · '+esc(aiStatus.chatModel):''}</small></details>${selected?`<p class="selected-context">선택 거래 · ${esc(state.transfers?.find(t=>t.id===selected)?.recipient)}</p>`:''}<div class="messages" aria-live="polite">${state.messages.length?messages():welcome}</div><div class="chat-tasks">${aiWorkflows()}${chatTransfer()}${chatRemittance()}${pending?.type==='inquire'?`<form data-form="ticket"><p>공유 거래 ${esc(pending.id)}</p><label>문의 내용<input name="subject" required></label><button class="primary">이 거래로 문의 접수</button></form>`:''}</div><form data-form="chat" class="chat-composer"><label>메시지<input required name="text" placeholder="${aiMode==='local'?aiPrompts[role]:prompts[role]}"></label><button class="primary">보내기</button></form><div class="chat-footer"><span>가상 은행 · 시연용</span>${btn('AI 평가','page:AI 평가')}</div></div>`:'';
  syncChatLayout();
  const log=chat.querySelector('.messages');
  if (log) log.scrollTop=log.scrollHeight;
}
function syncChatLayout() {
  const modal=mobileView.matches&&chatOpen;
  document.querySelector('.layout').classList.toggle('chat-visible',chatOpen);
  document.body.classList.toggle('chat-modal-open',modal);
  const backdrop=document.querySelector('#chat-backdrop');
  if (backdrop) backdrop.hidden=!modal;
  main.inert=modal;
  document.querySelector('.site-header').inert=modal;
  nav.inert=modal;
  chat.setAttribute('role',modal?'dialog':'complementary');
  chat.setAttribute('aria-label','온결 AI 상담');
  if (modal) chat.setAttribute('aria-modal','true'); else chat.removeAttribute('aria-modal');
  if (modal && !chat.contains(document.activeElement)) chat.querySelector('input[name="text"]')?.focus({preventScroll:true});
}
function chatSuggestions() {
  if (role==='personal') return aiMode==='local'?[['잔액 조회','잔액 알려줘'],['이체 약관','예약 이체 실패 약관'],['확인증 발급','이체확인증 발급']]:[['잔액증명서','잔액증명서 발급'],['이체 내역','이번 달 이체 내역'],['월세 확인','지난달 월세 찾아줘']];
  if (role==='business') return [['미수금 확인','미수금'],['정산 미리보기','D-101 D-102 정산 미리보기']];
  return [['접수 문의 확인','접수 문의']];
}
mobileView.addEventListener('change',()=>{if(state)syncChatLayout();});
rolePicker.onchange=()=>run(()=>login(rolePicker.value));
document.addEventListener('change',event=>{
  if(event.target.dataset.stepKind!==undefined){const index=Number(event.target.dataset.stepKind);captureWorkDraft();workDraft.steps[index]=defaultStep(event.target.value);render();return main.querySelector(`[name="kind-${index}"]`)?.focus();}
  if(event.target.id==='alert-kind'){const data=new FormData(event.target.form);editingAlert={...editingAlert,name:data.get('name'),kind:data.get('kind'),threshold:Number(data.get('threshold')),sourceKind:'all',enabled:data.get('enabled')==='on'};render();return main.querySelector('#alert-kind')?.focus();}
  if(event.target.dataset.workReportMode!==undefined){const index=Number(event.target.dataset.workReportMode),mode=event.target.value;captureWorkDraft();workDraft.steps[index]=mode==='record'?{kind:'settlement-report',settlementId:state.settlements[0]?.id||''}:{kind:'settlement-report',sourceStep:1};render();return main.querySelector(`[name="reportMode-${index}"]`)?.focus();}
  if(event.target.dataset.workSelection!==undefined){const index=Number(event.target.dataset.workSelection);captureWorkDraft();render();return main.querySelector(`[name="selection-${index}"]`)?.focus();}
  if (event.target.id==='ai-mode') { aiMode=event.target.value;render(); }
});
document.addEventListener('click', event=>{
  const trigger=event.target.closest('[data-action]');
  const action=trigger?.dataset.action;
  if (!action) return;
  const [name,id]=action.split(':');
  if (name==='retry') return run(lastRetry);
  if (name==='print') return print();
  if(name==='completion-dismiss'){completionNotice=undefined;main.querySelector('.completion-notice')?.remove();return;}
  if(name==='alert-editor-close'){editingAlert=undefined;return render();}
  if(name==='alert-edit'){editingAlert={...alertData.rules.find(r=>r.id===id)};return render();}
  if(name==='page'&&id==='맞춤 알림')return run(async()=>{alertData=await api('alert-list');page=id;if(mobileView.matches)chatOpen=false;render();});
  if(name==='page'&&id==='금융 생활')return run(async()=>{financialData=await api('financial-summary',financialFilters);page=id;if(mobileView.matches)chatOpen=false;render();});
  if(name==='page'&&id==='음성 전사')return run(async()=>{
    transcriptJobs=(await api('stt-list')).jobs;page=id;chatOpen=false;render();
  });
  if(name==='stt-seek'){
    const segment=transcriptJobs.find(job=>job.id===transcriptId)?.segments?.[Number(id)];
    const player=main.querySelector('#stt-player');
    if(segment&&player)player.currentTime=segment.start;
    return;
  }
  if(name==='stt-ticket-seek'){
    const ticket=state.tickets.find(item=>item.id===ticketAudio?.id);
    const segment=ticket?.voiceShare?.segments[Number(id)];
    const player=main.querySelector('#ticket-voice-player');
    if(segment&&player)player.currentTime=segment.start;
    return;
  }
  if (name==='page')return run(async()=>{page=id;if(mobileView.matches)chatOpen=false;await refresh();});
  if(name==='payee-use'){selectedPayee=state.payees.find(p=>p.id===id).name;page='이체';transferTab='instant';pending=undefined;if(mobileView.matches)chatOpen=false;return render();}
  if(name==='work-new'){workDraft={mode:'create',name:role==='business'?'기업 정산 업무':'나의 업무',steps:role==='business'?[defaultStep('settlement'),defaultStep('receivables-query'),defaultStep('settlement-report')]:[defaultStep('transfer'),defaultStep('card')]};return render();}
  if(name==='work-editor-close'){workDraft=undefined;return render();}
  if(['work-up','work-down','work-remove','work-add'].includes(name)){
    captureWorkDraft();const i=Number(id),steps=workDraft.steps;
    if(name==='work-add')steps.push(defaultStep(role==='business'?'receivables-query':'balance-document'));
    if(name==='work-remove')steps.splice(i,1);
    if(name==='work-up')[steps[i-1],steps[i]]=[steps[i],steps[i-1]];
    if(name==='work-down')[steps[i+1],steps[i]]=[steps[i],steps[i+1]];
    render();
    const next=name==='work-add'?steps.length-1:name==='work-up'?i-1:name==='work-down'?i+1:Math.min(i,steps.length-1);
    const target=main.querySelector(`[name="kind-${next}"]:not(:disabled)`);
    (target||main.querySelector('[data-action="work-add"]'))?.focus();
    return;
  }
  if(name==='work-document'){statement=activeWork.steps[Number(id)].result;page='계좌 서류';chatOpen=false;return render();}
  if(name==='work-edit'){const p=activeWork?.id===id?activeWork:workPlans.find(p=>p.id===id);workDraft={mode:'run',id:p.id,revision:p.revision,name:p.name,steps:p.steps.map(s=>({...s.definition})),frozen:p.steps.findIndex(s=>s.status!=='완료')};return render();}
  if(name==='template-edit'){const t=workTemplates.find(t=>t.id===id);workDraft={mode:'template',id:t.id,revision:t.revision,name:t.name,steps:t.steps.map(s=>({...s}))};return render();}
  if (name==='transfer-tab') {page='이체';transferTab=id;pending=undefined;if(mobileView.matches)chatOpen=false;return render();}
  if (name==='recurring-edit') {editingPlan=state.recurringPlans.find(p=>p.id===id);pending=undefined;return render();}
  if (name==='recurring-edit-cancel') {editingPlan=undefined;pending=undefined;return render();}
  if (name==='recurring-history-close') {planHistory=undefined;return render();}
  if (name==='bank-role') {
    if (role===id) {page='홈';return render();}
    return run(async()=>{rolePicker.value=id;await login(id);});
  }
  if (name==='prompt') {
    const input=chat.querySelector('input[name="text"]');
    input.value=chatSuggestions()[Number(id)][1];
    return input.form.requestSubmit();
  }
  if (name==='voice-evidence-chat') {
    chatOpen=true;
    render();
    const input=chat.querySelector('form[data-form="chat"] input[name="text"]');
    input.value='전사 근거 '+id;
    return input.form.requestSubmit();
  }
  if (name==='support-draft') {
    const form=trigger.closest('form');
    return run(async()=>{
      try{
        const result=await api('ai-ticket-draft',{id:form.dataset.id,attachmentRevision:Number(form.dataset.revision)});
        form.querySelector('.support-draft').innerHTML=`<p>${result.mode==='local'?'로컬 AI 근거 선택':'규칙 기반 초안'}</p>
          <pre>${esc(result.draft)}</pre>
          <details><summary>사용한 근거 보기</summary><ul>${result.evidence.map(fact=>`<li>${esc(fact)}</li>`).join('')}</ul></details>
          ${btn('초안을 답변 칸에 넣기','support-draft-insert')}`;
      }catch(error){
        if(error.status!==409&&error.status!==404)throw error;
        completionNotice={page,title:'최신 문의를 확인해 주세요',detail:error.message};
        await refresh();
      }
    });
  }
  if (name==='support-draft-insert') {
    const form=trigger.closest('form'),field=form.elements.reply;
    field.value=form.querySelector('.support-draft pre').textContent;
    field.focus();
    return;
  }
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
    if (statement) {page='계좌 서류';chatOpen=false;render();}
    return;
  }
  if (name==='inquire') {pending={type:'inquire',id};chatOpen=true;return render();}
  if (name==='chat-remittance-start') {pending={type:'chat-remittance-form'};return render();}
  if (name==='chat-remittance-edit' && pending?.type==='chat-remittance-preview') {pending={type:'chat-remittance-form',fields:pending.fields};return render();}
  if (name==='dismiss-preview') {pending=undefined;return render();}
  const confirmationId=name==='rule-approve'?rule?.id:pending?.id;
  run(async()=>{
    if(name==='attachment-download'){const a=await api('attachment-read',{id});const bytes=Uint8Array.from(atob(a.content),c=>c.charCodeAt(0)),url=URL.createObjectURL(new Blob([bytes],{type:a.mediaType}));const link=document.createElement('a');link.href=url;link.download=a.filename;link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);return;}
    if(['stt-open','stt-refresh','stt-retry'].includes(name)){
      if(name==='stt-retry')await api(name,{id});
      if(name==='stt-open'){
        const audio=await api('stt-audio',{id});
        const bytes=Uint8Array.from(atob(audio.content),character=>character.charCodeAt(0));
        if(transcriptAudio)URL.revokeObjectURL(transcriptAudio);
        transcriptAudio=URL.createObjectURL(new Blob([bytes],{type:'audio/wav'}));
        transcriptId=id;
      }
      transcriptJobs=(await api('stt-list')).jobs;
      return render();
    }
    if(name==='stt-ticket-audio'){
      const audio=await api(name,{id});
      const bytes=Uint8Array.from(atob(audio.content),character=>character.charCodeAt(0));
      if(ticketAudio)URL.revokeObjectURL(ticketAudio.url);
      ticketAudio={id,url:URL.createObjectURL(new Blob([bytes],{type:'audio/wav'}))};
      return render();
    }
    if(name==='alert-toggle'||name==='alert-delete'){const r=alertData.rules.find(r=>r.id===id);await api(name==='alert-delete'?name:'alert-update',name==='alert-delete'?{id,revision:r.revision}:{...Object.fromEntries(['id','revision','name','kind','threshold','sourceKind'].map(k=>[k,r[k]])),enabled:!r.enabled});editingAlert=undefined;return refresh();}
    if(name==='transaction-edit'){transactionDetail=await api('transaction-details',{id:decodeURIComponent(id)});page='거래 표시 관리';return render();}
    if(name==='finance-refresh'){financialData=await api('financial-summary',financialFilters);return render();}
    if(name==='login-history'){loginHistory=await api(name);return render();}
    if(name==='notification-read'){await api('notifications-read',{ids:[id]});return refresh();}
    if(name==='notifications-read-all'){await api(name);return refresh();}
    if(name==='payee-delete'){await api(name,{id});return refresh();}
    if(name==='ledger-reset'){ledgerFilters={};ledgerResult=undefined;return refresh();}
    if(name==='ledger-more'){const current=ledgerResult||state.ledger;const next=await api('ledger-search',{...ledgerFilters,offset:current.nextOffset,version:current.version});ledgerResult={...next,transactions:[...current.transactions,...next.transactions]};return render();}
    if(name==='work-open'){activeWork=await api('work-get',{id});page='내 업무';workDraft=undefined;if(mobileView.matches)chatOpen=false;return render();}
    if(name==='work-preview'||name==='work-cancel'){
      try{const result=await api(name,{id,revision:activeWork.revision});activeWork=result.plan||result;return refresh();}
      catch(error){if(error.status===409){activeWork=await api('work-get',{id});render();}throw error;}
    }
    if(name==='work-confirm'){const result=await api(name,{id});activeWork=result.plan;return refresh();}
    if(name==='template-run'||name==='template-delete'){const t=workTemplates.find(t=>t.id===id);const result=await api(name,{id,revision:t.revision});if(name==='template-run'){activeWork=result;workDraft=undefined;}return refresh();}
    if (name==='recurring-history' || name==='recurring-history-more') {
      const h=await api('recurring-history',{planId:id,...(name.endsWith('-more')?{beforeOccurrence:planHistory.beforeOccurrence}:{})});
      planHistory=name.endsWith('-more')?{...h,executions:[...planHistory.executions,...h.executions]}:h;return render();
    }
    if (name==='recurring-stop-preview') {pending={type:'recurring-stop',...await api(name,{planId:id})};return render();}
    if (name==='ai-check') {aiStatus=await api('ai-status');return render();}
    if (name==='ai-approve' || name==='ai-cancel' || name==='ai-retry') {
      const reply=await api(name==='ai-retry'?'ai-retry':'ai-resume',name==='ai-retry'?{workflowId:id}:{workflowId:id,approved:name==='ai-approve'});
      aiParent=reply.id;
      return refresh();
    }
    if (name==='receipt') {receipt=await api(name,{id});selected=id;page='확인증';chatOpen=false;return render();}
    if(name==='remittance-draft'){
      remittanceDraft=await api('remittance-draft-get',{id});
      page='해외송금 초안';chatOpen=false;return render();
    }
    if (name==='balance-statement' || name==='deposit-certificate') {
      const request=name==='deposit-certificate'?{kind:'term-deposit',depositId:id}:{kind:'balance'};
      statement=await api('statement',request);
      page='계좌 서류';
      chatOpen=false;
      return render();
    }
    if (name==='card-preview') {pending={type:'card',...await api(name)};return render();}
    if(name==='savings-close-preview'){pending={type:'savings-close',...await api(name,{id})};return render();}
    if(name==='card-cancel-preview'){pending={type:'card-cancel',...await api(name,{id})};return render();}
    if(name==='card-lost-preview'||name==='card-replacement-preview'){pending={type:name.replace('-preview',''),...await api(name)};return render();}
    if(name==='rule-disable-preview'){pending={type:'rule-disable',...await api(name)};return render();}
    if(name==='advice-match-preview'){pending={type:'batch-match',...await api(name,{id})};return render();}
    if(name==='rule-match-preview'){
      pending={type:'match',...await api(name,{id})};
      selectedInvoiceId=id;
      return render();
    }
    if (name==='cancel-preview') {pending={type:'cancel',...await api(name,{scheduleId:id})};return render();}
    const actionResult=await api(name,{id:confirmationId});
    const completed={
      'transfer-confirm':()=>({title:'가상 이체가 완료되었습니다',detail:`${actionResult.recipient} · ${won(actionResult.amount)}`,label:'방금 이체 확인증',action:'receipt:'+actionResult.id}),
      'schedule-confirm':()=>({title:'1회 이체 예약을 등록했습니다',detail:`${actionResult.recipient} · ${won(actionResult.amount)} · 모의 ${actionResult.day}일차 실행 예정`}),
      'cancel-confirm':()=>({title:'선택한 이체 예약을 취소했습니다',detail:`${actionResult.recipient} · ${won(actionResult.amount)}`}),
      'card-confirm':()=>({title:'카드 이용 상태를 변경했습니다',detail:actionResult.locked?'잠금 상태':'이용 가능 상태'}),
      'card-payment-confirm':()=>({title:'가상 카드 결제를 승인했습니다',detail:`${actionResult.merchant} · ${won(actionResult.amount)}`}),
      'card-cancel-confirm':()=>({title:'가상 카드 결제를 취소했습니다',detail:`${actionResult.merchant} · ${won(actionResult.amount)} 입출금 잔액 복구`}),
      'savings-open-confirm':()=>({title:'가상 예금 가입을 완료했습니다',detail:`${actionResult.contract.name} · 원금 ${won(actionResult.principal)} · 모의 만기 ${actionResult.maturityDate}`}),
      'savings-close-confirm':()=>({title:'가상 예금 지급을 완료했습니다',detail:`${actionResult.contract.name} · ${won(actionResult.payout.payout)} 입출금계좌로 지급`}),
      'match-confirm':()=>({title:'정산 확정 기록을 저장했습니다',detail:`${actionResult.invoiceId||'기업 정산'} · ${won(actionResult.total)} · 남은 미수금 ${won(actionResult.remaining)}`,...(actionResult.settlementId?{label:'방금 정산 보고서',action:'page:'+actionResult.settlementId}:{})}),
      'policy-publish-confirm':()=>actionResult.scheduled?{title:'공개 가상 문서 개정을 예약했습니다',detail:`${actionResult.documentId} · ${actionResult.effective} 적용`}:{title:'공개 가상 문서를 개정했습니다',detail:`${actionResult.documentId} · 정정 안내 ${actionResult.corrected}건`},
      'batch-match-confirm':()=>({title:'청구서 일괄 정산을 완료했습니다',detail:`${actionResult.settlements.length}건 · 합계 ${won(actionResult.total)} · 이월 ${won(actionResult.carryover)}`,label:'일괄 정산 보고서 보기',action:'page:'+actionResult.batchId})
    }[name];
    if(completed)completionNotice={...completed(),page};
    if(name==='settlement-correction-confirm')page=actionResult.id;
    if(name==='transfer-confirm')selectedPayee='';
    if(name==='rule-approve'||name==='rule-disable-confirm')rule=undefined;
    if(name.startsWith('recurring')) {editingPlan=planHistory=undefined;}
    pending=undefined;
    await refresh();
  });
});
document.addEventListener('keydown',event=>{
  if (!mobileView.matches || !chatOpen) return;
  if (event.key==='Escape') {event.preventDefault();chatOpen=false;render();nav.querySelector('[data-action="chat-toggle"]')?.focus();}
  if (event.key==='Tab') {
    const focusable=[...chat.querySelectorAll('button,input,select,textarea,summary')].filter(element=>!element.disabled && element.getClientRects().length);
    const first=focusable[0],last=focusable.at(-1);
    if (event.shiftKey && document.activeElement===first) {event.preventDefault();last?.focus();}
    else if (!event.shiftKey && document.activeElement===last) {event.preventDefault();first?.focus();}
  }
});
document.addEventListener('input',event=>{
  const source=event.target;
  if(!source.matches('form[data-form="deposit"] textarea[name="remittanceAdvice"]'))return;
  const reviewed=source.form.elements.reviewedAdviceLines;
  const status=source.form.querySelector('[data-advice-status]');
  if(reviewed.dataset.suggested===reviewed.value)reviewed.value='';
  delete reviewed.dataset.suggested;
  status.textContent='';
});
document.addEventListener('click',event=>{
  const mailButton=event.target.closest('[data-advice-mail]');
  if(mailButton){
    const form=mailButton.form;
    const input=form.elements.adviceMail;
    const file=input.files[0];
    const source=form.elements.remittanceAdvice;
    const original=source.value;
    return run(async()=>{
      if(!file||!file.name.toLowerCase().endsWith('.eml')||file.size<1||file.size>24576){
        throw new Error('24KB 이하의 EML 파일을 선택해 주세요.');
      }
      const {text}=await api('advice-mail',{payload:await readFileBase64(file)});
      if(!form.isConnected||source.value!==original||input.files[0]!==file)return;
      source.value=text;
      source.dispatchEvent(new Event('input',{bubbles:true}));
      source.focus();
    });
  }
  const button=event.target.closest('[data-advice-candidates]');
  if(button){
    const form=button.form;
    const source=form.elements.remittanceAdvice;
    const text=source.value;
    const reviewed=form.elements.reviewedAdviceLines;
    const status=form.querySelector('[data-advice-status]');
    return run(async()=>{
      if(!text.trim())throw new Error('송금 안내 원문을 입력해 주세요.');
      const previous=reviewed.value;
      const {targets}=await api('advice-candidates',{text});
      if(!form.isConnected||source.value!==text||reviewed.value!==previous)return;
      if(!targets.length){
        status.textContent='배분 후보를 찾지 못했습니다. 원문을 확인하고 청구서 번호와 금액을 직접 입력해 주세요.';
        return;
      }
      reviewed.value=targets.map(item=>item.invoiceId+'='+item.amount).join('\n');
      reviewed.dataset.suggested=reviewed.value;
      status.textContent='배분 후보를 입력했습니다. 원문과 대조한 뒤 필요한 항목을 수정해 주세요.';
      reviewed.focus();
    });
  }
});
document.addEventListener('submit',event=>{
  const form=event.target;
  if (!form.dataset.form) return;
  event.preventDefault();
  const data=new FormData(form);
  const requestId=crypto.randomUUID();
  run(async()=>{
    switch(form.dataset.form) {
      case 'new-ticket':await api('ticket',{subject:data.get('subject'),transferId:data.get('transferId')||null,attachments:await attachmentPayload(data.getAll('attachments').filter(f=>f.size))});break;
      case 'voice-ticket': {
        const segments=data.getAll('segment').map(value=>({index:Number(value),text:data.get('segment-text-'+value)}));
        if(!segments.length||segments.length>12)throw new Error('공유할 음성 구간을 1개에서 12개까지 선택해 주세요.');
        await api('ticket',{subject:data.get('subject'),voiceShare:{transcriptId:form.dataset.id,segments,
          reviewed:data.has('reviewed'),includeOriginal:data.has('includeOriginal')}});
        page='고객 문의';
        break;
      }
      case 'stt-create': {
        const file=data.get('audio');
        if(!file?.size||file.size>2097152)throw new Error('2MB 이하 WAV 파일을 선택해 주세요.');
        const job=await api('stt-create',{filename:file.name,content:await readFileBase64(file)});
        if(transcriptAudio)URL.revokeObjectURL(transcriptAudio);
        transcriptAudio=undefined;transcriptId=job.id;
        transcriptJobs=(await api('stt-list')).jobs;
        return render();
      }
      case 'alert':{const values={name:data.get('name'),kind:data.get('kind'),threshold:Number(data.get('threshold')),sourceKind:data.get('sourceKind')||'all',enabled:data.get('enabled')==='on'};if(editingAlert?.id){values.id=editingAlert.id;values.revision=editingAlert.revision;}await api(editingAlert?.id?'alert-update':'alert-create',values);editingAlert=undefined;break;}
      case 'transaction-annotation':await api('transaction-annotate',{id:transactionDetail.id,revision:transactionDetail.annotationRevision,alias:data.get('alias'),category:data.get('category')||null});transactionDetail=await api('transaction-details',{id:transactionDetail.id});break;
      case 'savings-open':pending={type:'savings-open',...await api('savings-open-preview',{productId:form.dataset.product,amount:Number(data.get('amount'))})};break;
      case 'chat-remittance':
      case 'remittance-draft': {
        const [currency,destination]=data.get('route').split(':');
        const {digits}=state.foreignExchange.accounts.find(account=>account.currency===currency);
        const amount=data.get('amount').trim();
        const format=digits===0?/^\d+$/:/^\d+(?:\.\d{1,2})?$/;
        if(!format.test(amount))throw new Error('통화의 소수 자리수에 맞게 금액을 입력해 주세요.');
        const [whole,fraction='']=amount.split('.');
        const amountMinor=Number(whole+fraction.padEnd(digits,'0'));
        const input={currency,destination,amountMinor,recipient:data.get('recipient'),purpose:data.get('purpose')};
        if(form.dataset.form==='chat-remittance'){
          pending={type:'chat-remittance-preview',fields:Object.fromEntries(data),...await api('remittance-draft-preview',input)};
        }else{
          remittanceDraft=await api('remittance-draft-create',input);
          page='해외송금 초안';chatOpen=false;
        }
        break;
      }
      case 'invoice':pending={type:'invoice',...await api('invoice-preview',{invoiceId:data.get('invoiceId'),customer:data.get('customer'),amount:Number(data.get('amount')),due:data.get('due')})};break;
      case 'deposit':pending={type:'deposit',...await api('deposit-preview',{payer:data.get('payer'),amount:Number(data.get('amount')),invoice:data.get('invoice'),receivedDate:data.get('receivedDate'),remittanceAdvice:data.get('remittanceAdvice'),reviewedAdviceLines:data.get('reviewedAdviceLines')})};break;
      case 'financial-summary':financialFilters={period:data.get('period'),horizon:Number(data.get('horizon'))};financialData=await api('financial-summary',financialFilters);return render();
      case 'preferences':await api('preferences-update',{accountAlias:data.get('accountAlias'),notifications:data.get('notifications')==='on'});break;
      case 'payee':await api('payee-create',{name:data.get('name'),alias:data.get('alias')});break;
      case 'ledger':{
        ledgerFilters={fromDate:data.get('fromDate')||null,toDate:data.get('toDate')||null,minAmount:data.get('minAmount')===''?null:Number(data.get('minAmount')),maxAmount:data.get('maxAmount')===''?null:Number(data.get('maxAmount')),name:data.get('name'),kind:data.get('kind'),direction:data.get('direction')};
        ledgerResult=await api('ledger-search',ledgerFilters);return render();
      }
      case 'card-limit':pending={type:'card-limit',...await api('card-limit-preview',{dailyLimit:Number(data.get('dailyLimit'))})};break;
      case 'card-payment':pending={type:'card-payment',...await api('card-payment-preview',{merchant:data.get('merchant'),amount:Number(data.get('amount')),category:data.get('category')})};break;
      case 'card-reissue':pending={type:'card-reissue',...await api('card-reissue-preview',{customerId:data.get('customerId')})};break;
      case 'work-parse':{const result=await api('work-parse',{text:data.get('text')});workDraft={mode:'create',name:result.name,steps:result.steps};break;}
      case 'work-editor':{
        captureWorkDraft();const d=workDraft,input={name:d.name,steps:d.steps};if(d.id){input.id=d.id;input.revision=d.revision;}
        const result=await api(d.mode==='template'?'template-update':d.id?'work-update':'work-create',input);
        if(d.mode!=='template')activeWork=result;workDraft=undefined;break;
      }
      case 'template-save':await api('template-save',{id:activeWork.id,revision:activeWork.revision,name:data.get('name')});break;
      case 'recurring': {
        const type=form.dataset.planId?'recurring-update':'recurring';
        const input={recipient:data.get('recipient'),amount:Number(data.get('amount')),unit:data.get('unit'),interval:Number(data.get('interval')),firstDate:data.get('firstDate'),remainingRuns:Number(data.get('remainingRuns'))};
        if(form.dataset.planId)input.planId=form.dataset.planId;
        pending={type,...await api(type+'-preview',input)};break;
      }
      case 'transfer': selectedPayee=data.get('recipient');pending={type:'transfer',...await api('transfer-preview',{recipient:selectedPayee,amount:Number(data.get('amount'))})}; break;
      case 'statement':
        statement=await api('statement',{kind:'transactions',month:data.get('month')});
        page='계좌 서류';
        break;
      case 'schedule': pending={type:'schedule',...await api('schedule-preview',{recipient:data.get('recipient'),amount:Number(data.get('amount')),days:Number(data.get('days'))})}; break;
      case 'clock': await api('clock',{days:Number(data.get('days'))});break;
      case 'match': {
        selectedInvoiceId=data.get('invoiceId');
        const ids=data.getAll('ids');
        const amounts=Object.fromEntries(ids.filter(id=>data.get('amount:'+id)).map(id=>[id,Number(data.get('amount:'+id))]));
        pending={type:'match',...await api('match-preview',{ids,amounts,invoiceId:selectedInvoiceId,overrideReason:data.get('overrideReason')})};
        break;
      }
      case 'batch-match': {
        const targets=batchTargets(data,'batch:');
        pending={type:'batch-match',...await api('batch-match-preview',{depositId:data.get('depositId'),targets,overrideReason:data.get('overrideReason')})};
        break;
      }
      case 'rule': rule=await api('rule-test',{text:data.get('text'),amountMode:data.get('amountMode')}); break;
      case 'policy-publish': {
        const fields=Object.fromEntries(data);
        if(!fields.effective)delete fields.effective;
        pending={type:'policy-publish',...await api('policy-publish-preview',fields)};
        break;
      }
      case 'settlement-correction':pending={type:'settlement-correction',...await api('settlement-correction-preview',{settlementId:form.dataset.id,reason:data.get('reason')})};break;
      case 'chat': {
        if (['chat-transfer','chat-match','chat-batch-match','chat-remittance-form','chat-remittance-preview'].includes(pending?.type)) pending=undefined;
        const text=data.get('text');
        const reply=await api(aiMode==='local'?'ai-chat':'chat',aiMode==='local'?{text,selected,requestId,parentId:aiParent}:{text,selected});
        if (aiMode==='local') aiParent=reply.id;
        if (reply.remittanceForm) pending={type:'chat-remittance-form'};
        else if (aiMode!=='local' && reply.proposal) pending={type:reply.proposal.matches?'chat-batch-match':role==='business'?'chat-match':'chat-transfer',...reply.proposal};
        break;
      }
      case 'transfer-query':
        await api('transfer-query',{month:data.get('month')||null,recipient:data.get('recipient')?.trim()||null,
          min:data.get('min')===''?null:Number(data.get('min')),max:data.get('max')===''?null:Number(data.get('max'))});
        aiParent=undefined;
        break;
      case 'ticket': await api('ticket',{subject:data.get('subject'),transferId:pending.id});pending=undefined;break;
      case 'attachment-replace': {
        const [attachment]=await attachmentPayload([data.get('attachment')]);
        await api('attachment-replace',{id:form.dataset.id,attachment,reason:data.get('reason')});
        break;
      }
      case 'ticket-evidence-request':
        await api('ticket-evidence-request',{id:form.dataset.id,request:data.get('request')});
        break;
      case 'ticket-evidence-submit': {
        const [attachment]=await attachmentPayload([data.get('attachment')]);
        await api('ticket-evidence-submit',{id:form.dataset.id,requestId:form.dataset.requestId,attachment});
        break;
      }
      case 'reply':
        try{
          await api('reply',{id:form.dataset.id,reply:data.get('reply'),attachmentRevision:Number(form.dataset.revision)});
        }catch(error){
          if(error.status!==409)throw error;
          completionNotice={page,title:'최신 문의를 확인해 주세요',detail:error.message};
          return refresh();
        }
        break;
      case 'assignment': await api('assign-ticket',{id:form.dataset.id,assignee:data.get('assignee')||null});break;
    }
    await refresh();
  });
});
run(()=>login('personal'));
export {};
