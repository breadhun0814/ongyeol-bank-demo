const main = document.querySelector('#main');
const chat = document.querySelector('#chat');
const nav = document.querySelector('#nav');
const rolePicker = document.querySelector('#role');
const notice = document.querySelector('#notice');
let token, state, pending, selected, rule, receipt, lastRetry, statement;
let page = '홈';
let role = 'personal';
const mobileView=matchMedia('(max-width: 900px)');
let chatOpen = !mobileView.matches || new URLSearchParams(location.search).get('chat') === '1';
let chatHasFocus = false;
let chatDraft = '';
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
let incomingReceipt;
let alertData,editingAlert;
let completionNotice;
let productData, productDetail, productCalculation, productComparison;
let savingsDetail, scheduleDetail;
let menuQuery='', navigationVisitQueue=Promise.resolve();
let cardProductsData,cardBenefitQuote;
let editingPayee,selectedPayeeId='',transferDraft={};
let internalTransferDraft={};
let productFilters={}, productCompareIds=[], productDraft={};
let remittanceDraft;
let transcriptJobs=[], transcriptId, transcriptAudio;
let ticketAudio;
let financialData,financialFilters={period:'this-month',horizon:30};
let financialCalendar,calendarMonth,calendarDay,calendarVisibleCount=20;
let billsData, maturityData, checkingDetail, goalDetail, billReceipt;
let billFilters={month:'',status:''},billFocusId;
let productAdminData,productAdminDetail,fundingData,billConnectionsData,billSource;
const everydayPages=['납부 기관 연결','청구서 원본','출금 계좌 연결','입출금계좌 관리','입출금계좌 내역','납부','납부 확인증','목표저축','목표저축 내역','만기 알림'];
const everydayLabels={'schedule-update':'예약 이체 변경','savings-link':'예·적금 연결 계좌 변경','extra-card-close':'추가 카드 해지','extra-card-open':'추가 카드 발급','extra-card-update':'추가 카드 설정','extra-card-pay':'추가 카드 결제','internal-schedule':'내부 예약 이체','dispute-refund':'이의제기 환급','internal-recipient-trust':'수취인 확인','internal-protection':'수취인 보호 설정','internal-transfer':'내부 이체','card-controls':'카드 사용 제어','card-dispute':'카드 결제 이의제기','goal-auto':'매달 자동모으기 등록·변경','goal-auto-stop':'매달 자동모으기 중지','bill-connection-open':'납부 기관 연결','bill-connection-update':'납부 기관 조건 변경','bill-connection-stop':'납부 기관 연결 해지','bill-sync':'연결 청구서 불러오기','bill-csv':'CSV 청구서 가져오기','bill-correction':'청구서 정정','funding-change':'출금 계좌 연결 변경','schedule':'예약 이체','recurring':'반복 이체','checking-open':'입출금계좌 개설','checking-default':'기본 계좌 변경','checking-close':'입출금계좌 해지','own-move':'내 계좌 이동','bill-import':'가상 청구서 불러오기','bill-pay':'가상 납부','bill-stop':'예약 납부 취소','goal-open':'목표저축 만들기','goal-move':'목표저축 금액 이동','goal-close':'목표저축 종료'};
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
  const mutation=!['login','state','receipt','statement','rule-test','ai-status','ai-list','ai-evaluation','ai-ticket-draft','work-list','work-get','work-parse','recurring-history','ledger-search','advice-candidates','advice-mail','advice-analyze','transaction-details','attachment-read','alert-list','login-history','financial-summary','financial-calendar','remittance-draft-get','stt-list','stt-audio','stt-ticket-audio'].includes(name) && !name.endsWith('-preview');
  const readProduct=['navigation-settings','schedule-detail','bill-connections','bill-csv-template','bill-correction-template','bill-source-read','funding-settings','product-admin-list','product-admin-detail','product-catalog','product-detail','product-compare','product-calculate','savings-account-detail','card-products','card-benefit-quote','account-overview','checking-list','checking-detail','bill-list','bill-receipt','goal-list','goal-detail','goal-auto-history','maturity-list'].includes(name);
  if (mutation && !readProduct && !retryKeys.has(signature)) retryKeys.set(signature,crypto.randomUUID());
  const headers={'Content-Type':'application/json',Authorization:'Bearer '+token};
  if (mutation && !readProduct) headers['Idempotency-Key']=retryKeys.get(signature);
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
  if(role==='admin'&&page==='상품 조건 관리')await refreshProductAdmin();
  if(role==='personal')await refreshEveryday();
  if(ticketAudio&&!state.tickets?.some(ticket=>ticket.id===ticketAudio.id&&ticket.voiceShare?.includeOriginal)){
    URL.revokeObjectURL(ticketAudio.url);ticketAudio=undefined;
  }
  if(role==='personal'&&ledgerResult)ledgerResult=await api('ledger-search',ledgerFilters);
  if(role==='personal'&&page==='예정 거래 달력')await loadFinancialCalendar();
  if(role==='personal'&&page==='금융 생활')financialData=await api('financial-summary',financialFilters);
  if(role==='personal'&&page==='맞춤 알림')alertData=await api('alert-list');
  if(role==='personal'&&page==='상품몰')productData=await api('product-catalog',productFilters);
  if(role==='personal'&&page==='예약 이체 상세'&&scheduleDetail)scheduleDetail=await api('schedule-detail',{id:scheduleDetail.schedule.id});
  if(role==='personal'&&page==='예·적금 계약 상세'&&savingsDetail)savingsDetail=await api('savings-account-detail',{id:savingsDetail.account.id});
  if(role==='personal'&&page==='카드 상품')cardProductsData=await api('card-products');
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
  chatDraft='';
  page='홈';
  pending=selected=rule=receipt=statement=editingPlan=planHistory=undefined;
  transferTab='instant';
  workPlans=[];workTemplates=[];activeWork=workDraft=undefined;
  selectedInvoiceId=undefined;
  ledgerFilters={};ledgerResult=undefined;selectedPayee='';
  loginHistory=securitySessions=undefined;revokeAllPrompt=false;revokeSessionId=undefined;internalTransferDraft={};
  transactionDetail=incomingReceipt=undefined;
  alertData=editingAlert=undefined;
  financialCalendar=calendarMonth=calendarDay=undefined;calendarVisibleCount=20;
  financialData=undefined;financialFilters={period:'this-month',horizon:30};
  billsData=maturityData=checkingDetail=goalDetail=billReceipt=undefined;
  billFilters={month:'',status:''};
  billFocusId=undefined;
  productAdminData=productAdminDetail=fundingData=billConnectionsData=billSource=undefined;
  productData=productDetail=productCalculation=productComparison=undefined;
  savingsDetail=scheduleDetail=undefined;menuQuery='';
  cardProductsData=cardBenefitQuote=undefined;
  editingPayee=undefined;selectedPayeeId='';transferDraft={};
  productFilters={};productCompareIds=[];productDraft={};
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
  const form=`<details class="ledger-filters" ${ledgerResult?'open':''}><summary>기간·금액·거래처 필터</summary><form data-form="ledger"><div class="form-grid"><label>조회 계좌<select name="accountId"><option value="">전체 계좌</option>${checkingOptions(f.accountId,true)}</select></label><label>시작일<input name="fromDate" type="date" value="${esc(f.fromDate||'')}"></label><label>종료일<input name="toDate" type="date" value="${esc(f.toDate||'')}"></label><label>최소 금액 (원)<input name="minAmount" type="number" min="0" max="100000000" step="1" value="${f.minAmount??''}"></label><label>최대 금액 (원)<input name="maxAmount" type="number" min="0" max="100000000" step="1" value="${f.maxAmount??''}"></label><label>받는 분·가맹점<input name="name" maxlength="40" value="${esc(f.name||'')}"></label><label>거래 종류<select name="kind">${options({all:'전체',transfer:'이체',card:'카드',savings:'예금 이동',own:'내 계좌 이동',bill:'납부',goal:'목표저축','internal-transfer':'내부 이체 입금'},f.kind)}</select></label><label>입출금 구분<select name="direction">${options({all:'전체',debit:'출금',credit:'입금·취소 금액 복구'},f.direction)}</select></label></div><div class="buttons"><button class="primary">거래 조회</button>${btn('필터 초기화','ledger-reset')}</div></form></details>`;
  const rows=result.transactions.map(t=>`<article class="ledger-entry"><div class="transaction-icon">${icon(t.kind==='card'?'card':'transfer')}</div><div class="transaction-info"><strong>${esc(t.name)}</strong><span>${date(t.at)} · ${({card:'카드',savings:'예금 이동',own:'내 계좌 이동',bill:'납부',goal:'목표저축',transfer:'이체','internal-transfer':'내부 이체 입금'})[t.kind]}</span><small>${esc(t.status)}${t.alias?' · 원본 '+esc(t.originalName):''}${t.kind==='card'?' · '+cardCategories[t.category]:''}</small></div><div class="transaction-amount"><strong class="${t.direction==='credit'?'credit':''}">${t.direction==='credit'?'+':'−'}${won(t.amount)}</strong>${t.kind==='transfer'?btn('거래 선택','select:'+t.sourceId):t.kind==='internal-transfer'?incomingReceiptButton(t.id):t.kind==='savings'?btn('예금 내역','page:예금 상품'):t.kind==='card'?btn('카드 내역','page:카드'):btn('관련 내역','page:'+(t.kind==='bill'?'납부':t.kind==='goal'?'목표저축':'입출금계좌 관리'))}${btn('표시·분류','transaction-edit:'+encodeURIComponent(t.id))}</div></article>`).join('');
  return panel('거래내역',form+`<div class="ledger-summary"><span>조회 ${result.total}건</span><span>출금 ${won(result.debitTotal)}</span><span>입금·복구 ${won(result.creditTotal)}</span></div><p class="muted">${esc(result.dateBasis)} · 가상 이체·카드 승인/취소·예금 원금/이자 이동 기록</p>`+(rows||'<div class="empty-state">'+icon('document')+'<p>조회 조건에 맞는 거래가 없습니다.</p></div>')+(result.nextOffset!==null?btn('이전 내역 더 보기','ledger-more'):'')+`<small class="muted">조회 시점 ${date(result.asOf)} · 원장 v${result.version}</small>`);
}
function payeesPage(){
  const e=editingPayee||{};
  return panel('받는 분 즐겨찾기',`<p class="muted">이름·시연 은행/계좌·기본 메모를 최대 20명까지 저장합니다. 실제 수취인 조회나 계좌 실명 확인은 하지 않습니다.</p><form data-form="payee"><label>받는 분 이름<input name="name" required maxlength="40" value="${esc(e.name||'')}"></label><label>표시 이름 (선택)<input name="alias" maxlength="40" value="${esc(e.alias||'')}" placeholder="예: 월세"></label><label>시연 은행명 (선택)<input name="bankName" maxlength="40" value="${esc(e.bankName||'')}" placeholder="예: 가상 새봄은행"></label><label>시연 계좌번호 (선택)<input name="accountNumber" maxlength="40" value="${esc(e.accountNumber||'')}" placeholder="예: DEMO-100-200"></label><label>기본 이체 메모 (선택)<input name="memo" maxlength="40" value="${esc(e.memo||'')}"></label><div class="buttons"><button>${editingPayee?.id?'받는 분 수정 저장':'받는 분 저장'}</button>${editingPayee?btn(editingPayee.id?'받는 분 수정 취소':'저장 입력 취소','payee-edit-cancel'):''}</div></form>`+state.payees.map(p=>`<div class="saved-work">${row(esc(p.alias||p.name),p.alias?esc(p.name):'')}${p.bankName?`<p>${esc(p.bankName)} · ${esc(p.accountNumber)}</p>`:''}${p.memo?`<p>기본 메모 · ${esc(p.memo)}</p>`:''}<div class="buttons">${btn('이 받는 분으로 이체','payee-use:'+p.id,true)}${btn('받는 분 수정','payee-edit:'+p.id)}${btn('즐겨찾기 삭제','payee-delete:'+p.id)}</div></div>`).join('')+(!state.payees.length?'<p class="muted">아직 저장한 받는 분이 없습니다.</p>':''));
}
function details(evidence, label='조회 범위·근거 보기') {
  if (!evidence) return '';
  const sources=(evidence.documents??[]).map(doc=>
    `<p><strong>${esc(doc.title)} · ${esc(doc.article)} · v${esc(doc.version)}</strong><br>적용 시작일 ${esc(doc.effective)}<br>${esc(doc.text)}</p>`).join('');
  const revision=evidence.previousDocumentId?`<p>이전 문서 ${esc(evidence.previousDocumentId)} · 개정 사유 ${esc(evidence.reason)}</p>`:'';
  const trace=evidence.trace;
  const quotes=(evidence.quotes||[]).map(q=>`<blockquote><p>${esc(q.quote)}</p><small>${esc(q.documentId)} · ${q.sentence}번 문장 · 서버 원문</small></blockquote>`).join('');
  const traceHtml=trace?`<p>${esc(trace.intent)} · ${esc(trace.tool)}<br>적용 기준일 ${esc(trace.asOf)} · 결과 ${esc(trace.count)}건 · ${esc(trace.elapsedMs)}ms</p>`:'';
  return `<details><summary>${esc(label)}</summary><p>${esc(evidence.scope)}</p><p>${date(evidence.at)} · 데이터 v${evidence.version}</p><p>근거 ID ${evidence.ids.map(esc).join(', ') || '조회 결과 0건'}</p>${revision}${quotes}${sources}${traceHtml}<small>${esc(evidence.model)}</small></details>`;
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
    const priorEvidence=m.type==='policy-correction'&&prior?details(prior.evidence,'이전 답변의 원문 근거'):'';
    const items=m.items?.length?`<ol>${m.items.map(item=>`<li>${esc(item.recipient)} · ${won(item.amount)} ${btn('이 거래 선택','select:'+item.id)}</li>`).join('')}</ol>`:'';
    const filters=m.type==='transfer-search'&&m.evidence?.scope?`<p class="muted transfer-search-scope">조회 조건 · ${esc(m.evidence.scope)}</p>${transferScopeChanges(m.filterChanges)}`:'';
    const edit=role==='personal'&&m===latestSearch&&m.filters?`<details><summary>조회 조건 수정</summary>
      <form data-form="transfer-query"><label>조회 월 (선택)<input name="month" type="month" value="${esc(m.filters.month)}"></label>
        <label>받는 분 (선택)<input name="recipient" maxlength="40" value="${esc(m.filters.recipient)}"></label>
        <label>최소 금액 (원)<input name="min" type="number" min="1" max="100000000" value="${esc(m.filters.min)}"></label>
        <label>최대 금액 (원)<input name="max" type="number" min="0" max="100000000" value="${esc(m.filters.max)}"></label>
        <button>수정한 조건으로 조회</button></form></details>`:'';
    const deposits=m.deposits?.length?`<ul>${m.deposits.map(item=>`<li>${esc(item.id)} · ${won(item.amount)}</li>`).join('')}</ul>`:'';
    const document=internalOutgoingReceiptList(m.internalOutgoingReceipts)+incomingReceiptList(m.incomingReceipts)+(m.incomingReceiptId?incomingReceiptButton(m.incomingReceiptId):'')+(m.billSourceId?btn('청구서 답변 원본 열기','everyday-bill-source:'+m.billSourceId):'')+(m.previousBillSourceId?btn('직전 청구서 원본 열기','everyday-bill-source:'+m.previousBillSourceId):'')+(m.calendarMonth?btn('관련 화면 열기','calendar-open:'+esc(m.calendarMonth)):(m.incomingAccountId?btn('입금 계좌 내역 열기','everyday-detail:'+m.incomingAccountId):m.everydayPage?btn('관련 화면 열기','page:'+m.everydayPage):''))+(m.statement?btn(m.statement.contract?.kind==='installment'?'발급한 적금 증명서 열기':m.statement.kind==='term-deposit'?'발급한 예금 증명서 열기':'발급한 잔액증명서 열기','chat-statement:'+m.id):'')+(m.remittanceForm?btn('채팅에서 초안 작성','chat-remittance-start'):'')+(m.remittanceDraftId?btn('저장한 해외송금 초안 열기','remittance-draft:'+m.remittanceDraftId):'')+(m.workPlanId?btn('업무 계획 열기','work-open:'+m.workPlanId):'')+(m.correctionId?btn('정정 보고서','page:'+m.correctionId):'');
    return `<div class="bubble ${m.user?'mine':''} ${prior?'correction':''}"><p>${esc(m.text)}</p>${filters}${edit}${m.type==='ticket-evidence-request'?btn('고객 문의에서 제출','page:고객 문의'):''}${items}${deposits}${details(m.evidence)}${aiDetails(m.ai)}${document}${chatProducts(m)}${m.accountOverview?btn('계좌 상세·이체 한도','page:계좌 상세'):''}${prior?`<details><summary>이전 답변</summary><p>${esc(prior.text)}</p>${priorEvidence}</details>`:''}${m.transferId?`<div class="buttons">${btn('이체확인증','receipt:'+m.transferId)} ${btn('이 거래에 문의','inquire:'+m.transferId)}</div>`:''}</div>`;
  }).join('');
}
function aiDetails(ai) {
  if (!ai) return '';
  return `<details><summary>AI 처리 기록</summary><p>${esc(ai.mode==='local'?'실제 로컬 모델 추론':ai.mode==='rules'?'규칙 기반 대체':ai.mode)} · ${esc(ai.model)}</p>${ai.warning?`<p>${esc(ai.warning)}</p>`:''}${ai.retrieval?`<p>검색 ${esc(ai.retrieval.method)} · 적용일 ${esc(ai.retrieval.asOf)}${ai.retrieval.fallback?' · '+esc(ai.retrieval.fallback):''}</p>`:''}<ol>${(ai.trace||[]).map(item=>`<li>${esc(item.node)} · ${esc(item.elapsedMs)}ms${item.corrected?'<p>모델 추출을 원문의 명시 조건으로 보정했습니다.</p>':''}${item.extracted?`<pre>${esc(JSON.stringify(item.extracted,null,2))}</pre>`:''}${item.documentIds?'<p>근거 '+item.documentIds.map(esc).join(', ')+'</p>':''}</li>`).join('')}</ol><p>앱의 모델 설정 · 로컬 기본 모델</p></details>`;
}
function aiWorkflows() {
  return aiRuns.filter(item=>['awaiting','failed','running'].includes(item.status)).slice(0,5).map(item=>{
    const p=item.proposal;
    const label=item.operation==='card-issue-confirm'?'AI 가상 체크카드 발급 확정':isEverydayOperation(item.operation)?'AI '+everydayLabel(item.operation)+' 확정':item.operation==='transfer-confirm'?'AI 이체 확정':item.operation==='card-confirm'?'AI 카드 변경 확정':
      item.operation==='batch-match-confirm'?'AI 일괄 정산 확정':item.operation==='savings-open-confirm'?'AI 상품 가입 확정':item.operation==='card-product-confirm'?'AI 카드 상품 변경 확정':item.operation==='transfer-limit-confirm'?'AI 이체 한도 변경 확정':'AI 정산 확정';
    const retryLabel=item.failureKind==='refresh-approval'?'최신 내용으로 다시 확인':'실패 단계 다시 시도';
    const content=p?(isEverydayOperation(item.operation)?everydayRows(p,item.operation):'')+(item.operation==='transfer-limit-confirm'?transferLimitRows(p):'')+(item.operation==='card-issue-confirm'?cardIssueRows(p):p.productContract?cardProductRows(p):p.contract?savingsChatRows(p):'')+(p.recipient&&!isEverydayOperation(item.operation)?row('받는 분',esc(p.recipient))+row('가상 금액',won(p.amount))+transferMetadata(p):'')+
      (item.operation==='card-confirm'?row('변경 후 카드 상태',p.locked?'잠금':'이용 가능'):'')+
      (p.matches?batchMatchRows(p):p.total&&p.ids?row('대상 청구서',esc(p.invoiceId||'INV-204'))+row('정산 금액',won(p.total))+row('포함 입금',p.ids.map(esc).join(', '))+row('확정 후 미수금',won(p.remaining)):'')+
      (p.balance!==undefined?row(p.contract?'가입 후 입출금 잔액':'이체 후 잔액',won(p.balance-p.amount)):''):'';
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
  if(pending?.type==='chat-everyday'&&pending.operation==='card-issue-confirm')return cardProductApproval({...pending,type:'card-issue'});
  if(pending?.type==='chat-everyday')return everydayApproval(pending);
  if(pending?.type==='chat-transfer-limit')return transferLimitApproval(pending);
  if(pending?.type==='chat-card-product')return cardProductApproval(pending);
  if(pending?.type==='chat-savings-open')return savingsApproval();
  if (pending?.type==='chat-batch-match') return panel('채팅 일괄 정산 미리보기',
    batchMatchRows(pending)+'<div class="buttons">'+btn('채팅 일괄 정산 확정','batch-match-confirm',true)+btn('미리보기 닫기','dismiss-preview')+'</div>');
  if (pending?.type==='chat-match') return panel('채팅 정산 미리보기',
    row('대상 청구서',esc(pending.invoiceId||'INV-204'))+
    row('포함 입금',pending.ids.map(esc).join(' + '))+row('정산 금액',won(pending.total))+
    row('확정 후 미수금',won(pending.remaining))+row('입금 예정일',esc(pending.due))+
    '<div class="buttons">'+btn('채팅 정산 확정','match-confirm',true)+btn('미리보기 닫기','dismiss-preview')+'</div>');
  if (pending?.type!=='chat-transfer') return '';
  return panel('채팅 이체 미리보기',
    row('받는 분',esc(pending.recipient))+row('이체 금액',won(pending.amount))+transferMetadata(pending)+
    row('이체 후 잔액',won(pending.balance-pending.amount))+
    '<div class="buttons">'+btn('채팅 이체 확정','transfer-confirm',true)+btn('미리보기 닫기','dismiss-preview')+'</div>');
}
function menuNormalize(value){return value.normalize('NFKC').toLocaleLowerCase('ko-KR').replace(/\s+/g,'');}
function menuInitials(value){return [...value].map(c=>{const n=c.charCodeAt(0)-0xAC00;return n>=0&&n<11172?'ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ'[Math.floor(n/588)]:c;}).join('');}
function menuMatches(item,query){
  const words=[item.label,...item.keywords].join(' '),plain=menuNormalize(words),initials=menuNormalize(menuInitials(words));
  return query.trim().split(/\s+/).filter(Boolean).every(part=>plain.includes(menuNormalize(part))||initials.includes(menuNormalize(part)));
}
function menuCard(item){
  const saved=state.navigation.favorites.includes(item.id);
  return `<article class="service-menu-card" data-menu-id="${esc(item.id)}"><button type="button" class="service-menu-open" data-action="${esc(item.action)}" aria-label="${esc(item.label)}"><strong>${esc(item.label)}</strong><span>${esc(item.keywords[0])}</span></button><button type="button" class="menu-favorite ${saved?'is-saved':''}" data-action="menu-favorite:${esc(item.id)}" aria-pressed="${saved}" aria-label="즐겨찾기 ${saved?'제거':'추가'}: ${esc(item.label)}">${saved?'★':'☆'}</button></article>`;
}
function menuResults(){
  const items=state.navigation.catalog.filter(item=>menuMatches(item,menuQuery));
  if(!items.length)return '<div class="menu-empty"><strong>검색 결과가 없습니다</strong><p>짧은 검색어나 다른 업무 이름으로 찾아보세요. 예: 계좌, 예약 변경, 납부.</p></div>';
  const groups=[...new Set(items.map(item=>item.group))];
  return groups.map(group=>`<div class="service-menu-group"><h3>${esc(group)}</h3><div class="service-menu-grid">${items.filter(item=>item.group===group).map(menuCard).join('')}</div></div>`).join('');
}
function menuShortcut(id,prefix){
  const item=state.navigation.catalog.find(item=>item.id===id);
  return item?`<button type="button" data-action="${esc(item.action)}" aria-label="${esc(prefix+': '+item.label)}">${esc(item.label)}</button>`:'';
}
function menuRecentContent(data){
  return `<div class="menu-shortcuts" data-menu-recent>${data.recent.map(item=>menuShortcut(item.id,'최근 이용')).join('')||'<p class="muted">메뉴를 이용하면 여기에 최대 8개를 표시합니다.</p>'}</div>${data.recent.length?btn('최근 이용 기록 지우기','menu-recent-clear'):''}`;
}
function personalMenuPage(){
  const data=state.navigation;
  if(!data)return heading('전체 메뉴');
  return heading('전체 메뉴')+panel('빠르게 찾는 은행 업무',`<div class="menu-search"><label>서비스 검색<input id="menu-search" type="search" maxlength="60" value="${esc(menuQuery)}" placeholder="계좌, 예약 변경, 납부 · 초성 검색 가능" autocomplete="off"></label><button type="button" data-action="menu-search-clear">검색어 지우기</button></div><p class="form-help">업무 이름이나 초성으로 찾고 별표를 눌러 자주 쓰는 메뉴를 저장하세요.</p>`)+
    panel('즐겨찾는 메뉴',`<p class="form-help">${data.favorites.length}/${data.favoriteLimit}개 · 현재 고객 계정에 저장합니다.</p><div class="menu-shortcuts" data-menu-favorites>${data.favorites.map(id=>menuShortcut(id,'즐겨찾는 메뉴')).join('')||'<p class="muted">아래 메뉴의 별표를 눌러 최대 6개를 추가하세요.</p>'}</div>`)+
    panel('최근 이용 메뉴',`<div data-menu-recent-panel>${menuRecentContent(data)}</div><p class="form-help">메뉴 이용 기록만 지웁니다. 금융 거래·승인·알림은 그대로 유지합니다.</p>`)+
    `<section aria-label="서비스 검색 결과"><h2>전체 서비스</h2><p id="menu-result-count" role="status" aria-live="polite">${data.catalog.filter(item=>menuMatches(item,menuQuery)).length}개 메뉴</p><div data-menu-results>${menuResults()}</div></section>`;
}
function updateMenuSearch(){
  const container=main.querySelector('[data-menu-results]');if(!container)return;
  container.innerHTML=menuResults();
  main.querySelector('#menu-result-count').textContent=state.navigation.catalog.filter(item=>menuMatches(item,menuQuery)).length+'개 메뉴';
}
async function menuAction(name,id){
  if(name==='menu-search-clear'){menuQuery='';const field=main.querySelector('#menu-search');if(field)field.value='';updateMenuSearch();field?.focus();return;}
  if(name==='menu-recent-clear'){state.navigation=await api('navigation-recent-clear');render();main.querySelector('#menu-search')?.focus();return;}
  const data=state.navigation,saved=data.favorites.includes(id);
  if(!saved&&data.favorites.length>=data.favoriteLimit)throw new Error('즐겨찾는 메뉴는 최대 '+data.favoriteLimit+'개까지 저장할 수 있습니다. 기존 메뉴의 별표를 먼저 해제해 주세요.');
  const favorites=saved?data.favorites.filter(value=>value!==id):[...data.favorites,id];
  try{state.navigation=await api('navigation-favorites',{revision:data.revision,favorites});}
  catch(error){if(error.status===409){state.navigation=await api('navigation-settings');render();}throw error;}
  render();main.querySelector('[data-action="menu-favorite:'+CSS.escape(id)+'"]')?.focus();
}
function recordMenuVisit(action){
  if(role!=='personal'||!state?.navigation)return;
  const item=state.navigation.catalog.find(item=>item.action===action);if(!item)return;
  const actor=token;
  navigationVisitQueue=navigationVisitQueue.catch(()=>{}).then(async()=>{
    if(token!==actor||role!=='personal')return;
    const latest=await api('navigation-visit',{menuId:item.id});
    if(token===actor&&role==='personal'&&state){state.navigation=latest;const recent=main.querySelector('[data-menu-recent-panel]');if(recent)recent.innerHTML=menuRecentContent(latest);}
  }).catch(()=>{});
}
function schedules() {
  return panel('예약 이체 · 모의 '+state.day+'일차',
    `<form data-form="schedule"><label>출금 계좌<select name="sourceAccountId">${checkingOptions(state.paymentAccounts?.schedule||'DEMO-CHECKING')}</select></label><label>예약 받는 분<input name="recipient" required maxlength="40"></label><label>예약 금액 (원)<input name="amount" type="number" required min="1"></label><label>며칠 후 실행<input name="days" type="number" required min="1" max="365" value="1"></label><button>예약 이체 미리보기</button></form>`+
    (pending?.type==='schedule'?row(esc(pending.recipient)+' · 모의 '+pending.day+'일차',won(pending.amount))+transferMetadata(pending)+btn('예약 확정','schedule-confirm',true):'')+
    (pending?.type==='cancel'?row(esc(pending.recipient),won(pending.amount))+btn('예약 취소 확정','cancel-confirm',true):'')+
    (state.schedules.length?state.schedules.map(item=>`<article class="everyday-history" data-schedule-id="${esc(item.id)}">${row(esc(item.recipient)+' · '+won(item.amount),esc(item.status))}<p>${esc(mockDayAfter(item.day-state.day))} · 모의 ${item.day}일차 · ${esc(checkingName(item.sourceAccountId))}${item.internal?' · 온결은행 내부 예약':''}</p><div class="buttons">${btn('예약 상세·변경','schedule-detail:'+item.id)}${item.status==='예약 중'?btn('예약 취소','cancel-preview:'+item.id):''}</div></article>`).join(''):'<p class="muted">예약 내역이 없습니다.</p>'));
}
function scheduleSnapshotRows(item){
  return row('받는 분',esc(item.recipient))+row('예약 금액',won(item.amount))+row('실행 예정일',esc(item.scheduledDate))+
    row('출금 계좌',esc(item.sourceAccount?.name||checkingName(item.sourceAccountId)))+row('예약 구분',item.internal?'온결은행 내부 예약':'가상 외부 이체');
}
function scheduleDetailPage(){
  if(!scheduleDetail)return heading('예약 이체 상세');
  const d=scheduleDetail,a=d.schedule;
  const draft=pending?.type==='everyday'&&pending.operation==='schedule-update-confirm'&&pending.scheduleId===a.id?pending:null;
  const form=a.status==='예약 중'?`<form data-form="everyday-schedule-update" data-id="${esc(a.id)}" data-revision="${a.revision}"><label>예약 출금 계좌<select name="sourceAccountId" required>${checkingOptions(draft?.sourceAccountId||a.sourceAccountId)}</select></label><label>변경할 예약 금액 (원)<input name="amount" type="number" min="1" max="100000000" step="1" required value="${draft?.amount||a.amount}"></label><label>변경할 실행 날짜<input name="scheduledDate" type="date" min="${mockDayAfter(1)}" max="${mockDayAfter(365)}" required value="${draft?.scheduledDate||a.scheduledDate}"></label><label>예약 변경 사유<input name="reason" maxlength="240" required value="${esc(draft?.reason||'')}"></label><button>예약 변경 미리보기</button></form>`:'<p class="muted">실행하거나 취소한 예약의 조건은 변경할 수 없습니다.</p>';
  const cancel=pending?.type==='cancel'&&pending.scheduleId===a.id?panel('예약 취소 내용 확인',row('받는 분',esc(pending.recipient))+row('취소할 금액',won(pending.amount))+row('취소할 실행일',esc(mockDayAfter(pending.day-state.day)))+btn('예약 취소 확정','cancel-confirm',true)+btn('미리보기 닫기','dismiss-preview')):'';
  return heading('예약 이체 상세')+btn('1회 예약으로 돌아가기','transfer-tab:schedule')+
    panel('현재 예약',row('처리 상태',esc(a.status))+scheduleSnapshotRows({...a,sourceAccount:d.sourceAccount})+row('예약 번호',`<code class="bill-code">${esc(a.id)}</code>`)+`<p class="form-help">${esc(d.notice)}</p>`+form+(a.status==='예약 중'?btn('이 예약 취소 미리보기','cancel-preview:'+a.id):'')+(d.transferId?btn('처리한 이체 확인증','receipt:'+d.transferId):''))+
    (draft?everydayApproval(draft):'')+cancel+panel('처음 등록한 예약',scheduleSnapshotRows(d.originalSchedule))+
    panel('예약 변경 이력',d.changes.length?`<details><summary>전체 예약 변경 ${d.changes.length}건 보기</summary>${d.changes.map(c=>`<article class="everyday-history">${row('변경 기준일',esc(c.mockDate))}${row('변경 사유',esc(c.reason))}<h3>변경 전</h3>${scheduleSnapshotRows(c.before)}<h3>변경 후</h3>${scheduleSnapshotRows(c.after)}<small>${date(c.at)}</small></article>`).join('')}</details>`:'<p class="muted">예약 조건 변경 이력이 없습니다.</p>');
}
const repeatLabel=p=>`${p.interval}${{day:'일',week:'주',month:'개월'}[p.unit]}마다`;
function recurring() {
  const p=editingPlan||{};
  const tomorrow=new Date(state.clockDate+'T12:00:00Z');tomorrow.setUTCDate(tomorrow.getUTCDate()+1);
  const preview=pending?.type?.startsWith('recurring')?pending:undefined;
  const unitOptions=Object.entries({month:'개월',week:'주',day:'일'}).map(([value,label])=>`<option value="${value}" ${p.unit===value?'selected':''}>${label}</option>`).join('');
  const form=`<p class="muted">모의 날짜 ${esc(state.clockDate)} 기준 · 관리자의 모의 시계 진행 시 실행됩니다.</p><form data-form="recurring" data-plan-id="${esc(p.id||'')}"><div class="form-grid"><label>출금 계좌<select name="sourceAccountId">${checkingOptions(p.sourceAccountId||(p.id?'DEMO-CHECKING':state.paymentAccounts?.recurring||'DEMO-CHECKING'))}</select></label><label>받는 분<input name="recipient" required maxlength="40" value="${esc(p.recipient||'')}"></label><label>회차별 금액 (원)<input name="amount" type="number" required min="1" max="100000000" step="1" value="${esc(p.amount||'')}"></label><label>첫 실행일<input name="firstDate" type="date" required min="${tomorrow.toISOString().slice(0,10)}" value="${esc(p.nextDate||tomorrow.toISOString().slice(0,10))}"></label><label>간격<input name="interval" type="number" min="1" max="12" step="1" required value="${p.interval||1}"></label><label>주기<select name="unit">${unitOptions}</select></label><label>앞으로 실행할 횟수<input name="remainingRuns" type="number" min="1" max="60" step="1" required value="${p.remainingRuns||12}"></label></div><p class="form-help">매월 같은 날짜에 실행하며, 해당 날짜가 없는 달은 말일에 실행합니다. 잔액 부족 회차는 재시도하지 않고 다음 회차로 넘어갑니다.</p><div class="buttons"><button class="primary">${p.id?'반복 이체 변경 미리보기':'반복 이체 미리보기'}</button>${p.id?btn('편집 취소','recurring-edit-cancel'):''}</div></form>`;
  const previewHtml=!preview?'':panel(preview.type==='recurring-stop'?'반복 이체 해지 확인':'반복 이체 내용 확인',
    preview.type==='recurring-stop'?row('받는 분',esc(preview.previous.recipient))+row('해지 후','남은 회차 실행 중지 · 기존 이력 보존')+btn('반복 이체 해지 확정','recurring-stop-confirm',true):
    (preview.previous?row('변경 전',esc(preview.previous.recipient)+' · '+won(preview.previous.amount)+' · '+repeatLabel(preview.previous)):'')+row('받는 분',esc(preview.recipient))+transferMetadata(preview)+row('회차별 금액',won(preview.amount))+row('첫 실행일',esc(preview.firstDate))+row('주기',repeatLabel(preview))+row('앞으로 시도할 횟수',preview.remainingRuns+'회')+row('예정 금액 합계',won(preview.estimatedTotal))+'<p class="muted">현재 잔액을 미리 차감하지 않습니다. 실행일의 잔액에 따라 처리 결과가 달라집니다.</p>'+btn(preview.type==='recurring-update'?'반복 이체 변경 확정':'반복 이체 등록 확정',preview.type+'-confirm',true));
  const plans=(state.recurringPlans||[]).map(item=>`<article class="repeat-plan"><div class="section-heading"><h3>${esc(item.recipient)}</h3><span class="status-tag">${esc(item.status)}</span></div><p class="repeat-amount">${won(item.amount)} <small>· ${repeatLabel(item)}</small></p>${row('출금 계좌',esc(checkingName(item.sourceAccountId)))}${row('다음 실행일',esc(item.nextDate||'실행 종료'))}${row('처리한 회차 / 총 회차',item.processed+' / '+item.totalRuns+'회')}<div class="buttons">${item.status==='진행 중'?btn('변경','recurring-edit:'+item.id)+btn('해지','recurring-stop-preview:'+item.id):''}${btn('실행·변경 이력','recurring-history:'+item.id)}</div></article>`).join('');
  return panel(p.id?'반복 이체 변경':'새 반복 이체',form)+previewHtml+panel('나의 반복 이체',plans||'<p class="muted">등록한 반복 이체가 없습니다.</p>')+recurringHistory();
}
function recurringHistory() {
  const h=planHistory;if(!h)return '';
  return panel(esc(h.plan.recipient)+' · 실행·변경 이력',`<div class="buttons">${btn('이력 닫기','recurring-history-close')}</div><h3>회차별 처리</h3>${h.executions.length?h.executions.map(e=>`<div class="history-entry">${row(e.occurrence+'회차 · '+esc(e.dueDate),esc(e.status))}${row(esc(e.recipient),won(e.amount))}${row('출금 계좌',esc(e.sourceAccount?.name||checkingName(e.sourceAccountId)))}${e.transferId?btn('이체확인증','receipt:'+e.transferId):'<small>출금되지 않았습니다.</small>'}</div>`).join(''):'<p>아직 실행한 회차가 없습니다.</p>'}${h.beforeOccurrence?btn('이전 회차 더 보기','recurring-history-more:'+h.plan.id):''}<h3>등록·변경·해지</h3>${h.changes.map(c=>`<details class="history-entry"><summary>${esc(c.action)} · ${date(c.at)}</summary>${c.before?row('이전',esc(c.before.recipient)+' · '+won(c.before.amount)+' · '+repeatLabel(c.before)):''}${row('이후',esc(c.after.recipient)+' · '+won(c.after.amount)+' · '+repeatLabel(c.after))}${c.before?row('이전 출금 계좌',esc(c.before.sourceAccount?.name||checkingName(c.before.sourceAccountId))):''}${row('등록 출금 계좌',esc(c.after.sourceAccount?.name||checkingName(c.after.sourceAccountId)))}${row('계획 상태',esc(c.after.status))}${row('당시 예정 회차',c.after.remainingRuns+'회')}${row('변경 주체',esc(c.by))}</details>`).join('')}${h.olderChangesOmitted?'<p class="muted">최근 변경 50건을 표시합니다.</p>':''}`);
}
function transferPage() {
  const tabs=`<div class="transfer-tabs" aria-label="이체 종류">${[['instant','즉시 이체'],['schedule','1회 예약'],['recurring','반복 이체'],['payees','받는 분']].map(([id,label])=>`<button data-action="transfer-tab:${id}" type="button" aria-pressed="${transferTab===id}">${label}</button>`).join('')}</div>`;
  const a=state.accountOverview,payee=state.payees.find(p=>p.id===selectedPayeeId&&p.name===selectedPayee);
  const recent=state.transfers.slice(0,5);
  const instant=panel('즉시 이체',row('기본 계좌 기준 이체 가능 금액',won(Math.min(state.checking.accounts.find(c=>c.id===state.checking.defaultAccountId).balance,a.limits.perTransfer,a.instantRemainingToday)))+`<p class="form-help">1회 한도 ${won(a.limits.perTransfer)} · 오늘 남은 즉시 이체 한도 ${won(a.instantRemainingToday)}</p>${btn('계좌 상세·이체 한도','page:계좌 상세')}<form data-form="transfer"><label>출금 계좌<select name="sourceAccountId">${checkingOptions(transferDraft.sourceAccountId)}</select></label><label>받는 분<input name="recipient" required maxlength="40" placeholder="예시 홍길동"></label>${payee?.bankName?`<div data-selected-payee><p>저장한 시연 수취 정보 · ${esc(payee.bankName)} · ${esc(payee.accountNumber)}</p></div>`:''}<label>금액 (원)<input name="amount" type="number" required min="1" max="100000000" step="1" value="${esc(transferDraft.amount||'')}" placeholder="50000"></label><label>보내는 분 표시 (선택)<input name="senderName" maxlength="20" value="${esc(transferDraft.senderName||'')}" placeholder="입력하지 않으면 별도 표시 없음"></label><label>이체 메모 (선택)<input name="memo" maxlength="40" value="${esc(transferDraft.memo||'')}" placeholder="예: 11월 회비"></label><button class="primary">이체 미리보기</button></form>`)+(pending?.type==='transfer'?panel('이체 내용을 확인해 주세요',row(esc(pending.recipient),won(pending.amount))+transferMetadata(pending)+row('이체 후 잔액',won(pending.balance-pending.amount))+btn('가상 이체 확정','transfer-confirm',true)):'')+(recent.length?panel('최근 이체로 다시 준비',recent.map(t=>row(esc(t.recipient)+' · '+won(t.amount),btn('다시 이체 준비','transfer-again:'+t.id))).join('')):'');
  return heading('가상 이체')+tabs+(transferTab==='payees'?payeesPage():transferTab==='recurring'?recurring():transferTab==='schedule'?schedules()+internalSchedulePanel():instant+
    panel('온결은행 내부 이체',`<form data-form="everyday-internal-transfer"><label>내부 이체 출금 계좌<select name="sourceAccountId">${checkingOptions(internalTransferDraft.sourceAccountId)}</select></label><label>받는 분 시연 계좌번호<input name="accountNumber" placeholder="OG-DEMO-…" maxlength="38" value="${esc(internalTransferDraft.accountNumber||'')}" required></label><label>내부 이체 금액 (원)<input name="amount" type="number" min="1" max="100000000" step="1" value="${esc(internalTransferDraft.amount||'')}" required></label><label>내부 이체 메모 (선택)<input name="memo" maxlength="40" value="${esc(internalTransferDraft.memo||'')}" placeholder="보내는 계정에만 표시"></label><button>내부 이체 미리보기</button></form>`)+retailApproval('internal-transfer-confirm'));
}
const workKinds={'transfer':'가상 이체','card':'카드 잠금·해제','balance-document':'잔액증명서 발급','transactions-document':'이체 거래내역서 발급','balance-query':'잔액 조회','transactions-query':'이체·카드 거래 조회','settlement':'기업 입금 정산','batch-settlement':'여러 청구서 일괄 정산','receivables-query':'기업 미수금 조회','settlement-report':'정산 보고서 확인'};
const businessKinds=['settlement','batch-settlement','receivables-query','settlement-report'];
const periods={'all':'전체 기간','this-month':'이번 달','last-month':'지난달'};
const defaultStep=kind=>kind==='transfer'?{kind,recipient:'',amount:10000,sourceAccountId:'DEMO-CHECKING'}:kind==='card'?{kind,locked:true}:['transactions-document','transactions-query'].includes(kind)?{kind,period:'last-month'}:kind==='settlement'?{kind,invoiceId:selectedInvoiceId||state.invoices[0]?.id,selection:'matching-unprocessed',period:'all'}:kind==='settlement-report'?{kind,sourceStep:1}:{kind};
function stepDescription(d) {
  if(d.kind==='batch-settlement')return [esc(d.depositId),...(d.targets??[]).map(t=>esc(t.invoiceId)+' '+won(t.amount))].filter(Boolean).join(' · ');
  if(d.kind==='settlement')return `${esc(d.invoiceId)} · ${d.selection==='explicit'?esc(d.ids.join(' + ')):periods[d.period]+' · 시작 시점의 번호 일치 미처리 입금'}${d.overrideReason?' · 수동 대조: '+esc(d.overrideReason):''}`;
  if(d.kind==='receivables-query')return '미수금 조회 · '+esc(d.invoiceId||'전체 청구서');
  if(d.kind==='settlement-report')return d.sourceStep?`${d.sourceStep}단계에서 확정한 정산 보고서`:esc(d.settlementId)+' 정산 보고서';
  return d.kind==='transfer'?`${esc(d.recipient)} · ${won(d.amount)} · 출금 ${esc(checkingName(d.sourceAccountId))}`:d.kind==='card'?(d.locked?'카드 잠금':'카드 잠금 해제'):['transactions-document','transactions-query'].includes(d.kind)?periods[d.period]+' · '+workKinds[d.kind]:workKinds[d.kind];
}
function captureWorkDraft() {
  const form=document.querySelector('form[data-form="work-editor"]');if(!form||!workDraft)return;
  const data=new FormData(form);workDraft.name=data.get('name');
  workDraft.steps=workDraft.steps.map((old,index)=>{
    if(index<(workDraft.frozen||0))return old;
    const kind=data.get('kind-'+index)||old.kind;
    if(kind==='transfer')return {kind,recipient:data.get('recipient-'+index)||'',amount:Number(data.get('amount-'+index)),sourceAccountId:data.get('sourceAccountId-'+index)||'DEMO-CHECKING'};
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
  return panel(d.mode==='template'?'앞으로 사용할 양식 수정':d.id?'이번 실행만 수정':'업무 계획 구성',`<p class="muted">${d.mode==='template'?'이미 생성한 업무는 그대로 유지됩니다. 변경한 양식은 다음 실행부터 사용합니다.':'완료한 단계는 보존됩니다. 저장만으로 금융 업무를 실행하지 않습니다.'}</p><form data-form="work-editor"><label>업무 이름<input name="name" required maxlength="60" value="${esc(d.name)}"></label>${d.steps.map((s,i)=>`<fieldset class="work-editor-step" ${i<(d.frozen||0)?'disabled':''}><legend>${i+1}단계 ${i<(d.frozen||0)?'· 완료 보존':''}</legend><label>업무 종류<select name="kind-${i}" data-step-kind="${i}">${Object.entries(workKinds).filter(([value])=>businessKinds.includes(value)===(role==='business')).map(([value,label])=>`<option value="${value}" ${s.kind===value?'selected':''}>${label}</option>`).join('')}</select></label>${businessKinds.includes(s.kind)?businessWorkFields(s,i):s.kind==='transfer'?`<div class="form-grid"><label>출금 계좌<select name="sourceAccountId-${i}">${checkingOptions(s.sourceAccountId||'DEMO-CHECKING')}</select></label><label>받는 분<input name="recipient-${i}" required maxlength="40" value="${esc(s.recipient)}"></label><label>원화 금액<input name="amount-${i}" type="number" min="1" max="100000000" step="1" required value="${s.amount}"></label></div>`:s.kind==='card'?`<label>변경할 상태<select name="locked-${i}"><option value="true" ${s.locked?'selected':''}>잠금</option><option value="false" ${!s.locked?'selected':''}>잠금 해제</option></select></label>`:['transactions-document','transactions-query'].includes(s.kind)?`<label>조회 기간<select name="period-${i}">${Object.entries(periods).map(([value,label])=>`<option value="${value}" ${s.period===value?'selected':''}>${label}</option>`).join('')}</select></label>`:'<p>실행 시점의 잔액을 확인합니다.</p>'}${i>=(d.frozen||0)?`<div class="buttons">${i>(d.frozen||0)?btn('위로','work-up:'+i):''}${i<d.steps.length-1?btn('아래로','work-down:'+i):''}${d.steps.length>1?btn('단계 삭제','work-remove:'+i):''}</div>`:''}</fieldset>`).join('')}<div class="buttons">${d.steps.length<6?btn('단계 추가','work-add'):''}<button class="primary">${d.mode==='template'?'양식 변경 저장':d.id?'이번 업무 변경 저장':'업무 계획 저장'}</button>${btn('편집 닫기','work-editor-close')}</div></form>`);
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
  if(page==='입금 확인증'&&incomingReceipt){
    const r=incomingReceipt;
    const account=state.checking.accounts.find(a=>a.id===r.accountId);
    return `<section class="receipt"><div class="document-seal">${icon('shield')} 온결은행 · 가상 금융 서비스</div>
      <h1>가상 입금 확인증</h1><p>온결은행 내부 이체 · 시연용</p>${row('입금 계좌',esc(account?.name||''))}
      ${row('시연 계좌번호',esc(account?.number||''))}${row('입금 금액',won(r.amount))}${row('입금 시각',date(r.at))}
      ${row('처리 상태',esc(r.status))}<p class="document-id">거래 ID ${esc(r.groupId)}</p>
      <div class="buttons">${btn('인쇄·PDF 저장','print')}${btn('입출금계좌 관리','page:입출금계좌 관리')}</div></section>`;
  }
  if(everydayPages.includes(page))return everydayPage();
  if(page==='음성 전사')return transcriptionPage();
  if(page==='외화 계좌')return foreignExchangePage();
  if(page==='해외송금 초안' && remittanceDraft)return remittanceDraftPage();
  if(page==='고객 문의')return inquiriesPage();
  if(page==='맞춤 알림')return alertsPage();
  if(page==='거래 표시 관리')return transactionEditor();
  if(page==='상품몰')return productMall();
  if(page==='상품 상세')return productDetailPage();
  if(page==='상품 비교')return productComparePage();
  if(page==='예약 이체 상세')return scheduleDetailPage();
  if(page==='예·적금 계약 상세')return savingsDetailPage();
  if(page==='카드 상품')return cardProductsPage();
  if(page==='계좌 상세')return accountOverviewPage();
  if(page==='예금 상품')return savingsPage();
  if(page==='정기 적금')return savingsPage(true);
  if(page==='예정 거래 달력')return financialCalendarPage();
  if(page==='금융 생활')return financialPage();
  if(page==='설정')return settingsPage();
  if(page==='내 업무')return workPage();
  if (page==='계좌') return heading('내 계좌')+everydayNavigation()+portfolioSummary()+panel(esc(state.preferences.accountAlias),row('가상 원화 잔액',won(state.balance))+btn('입출금계좌 상세·한도','page:계좌 상세'))+savingsAccounts()+panel('외화 계좌',btn('외화 계좌 보기','page:외화 계좌'))+ledgerPanel()+
    panel('서류 발급',btn('잔액증명서 발급','balance-statement')+
      '<form data-form="statement"><label>거래내역서 조회 월 (선택)<input type="month" name="month"></label><button>이체 거래내역서 발급</button></form>');
  if (page==='계좌 서류' && statement) {
    if (statement.kind==='term-deposit') return depositCertificate();
    const balance=statement.kind==='balance';
    const body=balance?row('발급 시점 잔액',won(statement.balance)):
      row('조회 기간',esc(statement.month||'전체 기간'))+row('이체 건수',statement.transfers.length+'건')+row('이체 합계',won(statement.total))+
      statement.transfers.map(item=>row(date(item.at)+' · '+esc(item.recipient),won(item.amount))).join('');
    return `<section class="receipt"><h1>${balance?'가상 잔액증명서':'가상 이체 거래내역서'}</h1><p>시연용 · 온결은행</p>
      ${row('계좌',esc(statement.account))}${statement.demoAccountNumber?row('시연 계좌번호',esc(statement.demoAccountNumber)):''}${row('발급 일시',date(statement.issuedAt))}${row('원장 버전','v'+esc(statement.version))}${body}
      <div class="buttons">${btn('계좌로 돌아가기','page:계좌')}${btn('인쇄·PDF 저장','print')}</div></section>`;
  }
  if (page==='이체') return transferPage();
  if (page==='카드') return cardPage();
  if (page==='전체') return personalMenuPage();
  if (page==='알림함') return heading('알림함')+btn('맞춤 알림 설정','page:맞춤 알림')+panel('앱 알림',row('읽지 않은 알림',state.notifications.filter(n=>!n.readAt).length+'건')+btn('모두 읽음','notifications-read-all')+state.notifications.map(n=>`<article class="notification-item ${n.readAt?'is-read':''}"><p>${esc(n.text)}</p><div><small>${n.at?date(n.at):'기록 시각 미확인'} · ${n.readAt?'읽음':'읽지 않음'}</small>${!n.readAt?btn('읽음 표시','notification-read:'+n.id):''}</div></article>`).join('')+(!state.notifications.length?'<p class="muted">알림이 없습니다.</p>':''));
  if (page==='AI 작동 방식') return heading('AI 작동 방식')+panel('연결 상태',`<p>${esc(aiStatus?.reason)} · ${esc(aiStatus?.chatModel)} · 임베딩 ${esc(aiStatus?.embeddingModel)}</p><p>LangGraph · SQLite 저장 / Qdrant 로컬 검색</p>${btn('AI 연결 확인','ai-check')}`)+panel('관찰 가능한 처리 기록',state.messages.filter(m=>m.evidence||m.ai).map(m=>transferScopeChanges(m.filterChanges)+details(m.evidence)+aiDetails(m.ai)).join('')||'아직 조회 기록이 없습니다.')+panel('평가','검색과 로컬 기본 모델 검사는 검증 문서에 기록되어 있습니다.');
  if (page==='확인증' && receipt) return `<section class="receipt"><div class="document-seal">${icon('shield')} 온결은행 · 가상 금융 서비스</div><h1>가상 이체확인증</h1><p>시연용 · 온결은행</p>${row('받는 분',esc(receipt.recipient))}${row('가상 이체 금액',won(receipt.amount))}${transferMetadata(receipt)}${receipt.destinationNumber?row('입금 시연 계좌번호',esc(receipt.destinationNumber)):''}${row('이체 일시',date(receipt.at))}${row('은행 처리 상태',esc(receipt.status))}${row('수취인 확인',esc(receipt.recipientStatus))}<p class="document-id">거래 ID ${esc(receipt.id)}</p><div class="buttons">${btn('인쇄·PDF 저장','print')}${btn('이 거래에 문의','inquire:'+receipt.id)}${receipt.destinationNumber?btn('이 확인증으로 다시 이체 준비','transfer-again:'+receipt.id)+btn('받는 계좌 즐겨찾기','receipt-payee'):''}</div></section>`;
  return personalHome();
}
function bankCard() {
  return `<div class="bank-card" aria-label="온결 가상 체크카드"><div class="bank-card-top"><strong>온결</strong><span>CHECK</span></div><div class="card-chip" aria-hidden="true"></div><p>${esc(state.card?.benefits?.product.name||'가상 체크카드')}</p><div class="bank-card-bottom"><span>ONGYEOL</span><strong>${state.card?.lost?'분실 신고':state.locked?'잠금 상태':'이용 가능'}</strong></div></div>`;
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
  const list=state.tickets.map(t=>`<article class="inquiry-item">${row(esc(t.subject),`<span class="status-tag">${esc(t.status)}</span>`)}<p class="muted">${t.transferId?'선택한 이체를 공유한 문의':'일반 문의'} · ${date(t.at)}</p>${disputeDetails(t)+disputeRefund(t)+attachmentsHtml(t.attachments,true)}${voiceShareHtml(t)}${ticketEvidenceHtml(t,true)}${t.reply?`<div class="staff-reply"><strong>직원 답변</strong><p>${esc(t.reply)}</p></div>`:'<p class="muted">배정된 직원이 확인 후 답변을 남깁니다.</p>'}</article>`).join('');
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
  const d=editingAlert||{name:'잔액 확인',kind:'balance-below',threshold:100000,sourceKind:'all',accountId:'DEMO-CHECKING',enabled:true};
  const kinds={all:'모든 출금',transfer:'즉시·예약·반복 이체',card:'카드 승인',savings:'예적금 가입·납입',bill:'청구서 납부',goal:'목표저축 모으기',own:'내 계좌 이동'};
  const cards=alertData.rules.map(r=>`<article class="saved-work">${row(esc(r.name),r.enabled?'사용 중':'중지')}${row('대상 계좌',esc(r.account?.name||checkingName(r.accountId)))}<p>${r.kind==='balance-below'?'입출금 잔액이 '+won(r.threshold)+' 이상에서 미만이 될 때':(r.kind==='internal-incoming'?'내부 이체 입금':kinds[r.sourceKind])+' · 한 건 '+won(r.threshold)+' 이상'}</p><div class="buttons">${btn('조건 수정','alert-edit:'+r.id)}${r.account?.status==='해지 완료'?'<small>계좌 해지로 중지 · 조건 수정에서 새 계좌를 선택해 주세요.</small>':btn(r.enabled?'알림 중지':'알림 켜기','alert-toggle:'+r.id)}${btn('알림 삭제','alert-delete:'+r.id)}</div>${alertChangeRows(r)}</article>`).join('');
  return heading('맞춤 알림')+panel(d.id?'알림 조건 수정':'새 알림 조건',`<form data-form="alert"><label>대상 입출금계좌<select name="accountId" required>${alertAccountOptions(d.accountId)}</select></label><label>알림 이름<input name="name" required maxlength="40" value="${esc(d.name)}"></label><label>알림 종류<select name="kind" id="alert-kind" aria-label="알림 종류"><option value="balance-below" ${d.kind==='balance-below'?'selected':''}>잔액이 기준 미만으로 내려갈 때</option><option value="large-outgoing" ${d.kind==='large-outgoing'?'selected':''}>한 번의 출금이 기준 이상일 때</option><option value="internal-incoming" ${d.kind==='internal-incoming'?'selected':''}>내부 이체 입금이 기준 이상일 때</option></select></label><label>기준 금액 (원)<input name="threshold" type="number" required min="1" max="100000000" step="1" value="${d.threshold}"></label>${d.kind==='large-outgoing'?`<label>적용할 출금<select name="sourceKind" aria-label="적용할 출금">${Object.entries(kinds).map(([value,label])=>`<option value="${value}" ${d.sourceKind===value?'selected':''}>${label}</option>`).join('')}</select></label>`:''}<label class="toggle-label"><input name="enabled" type="checkbox" ${d.enabled?'checked':''}> 알림 사용</label><p class="form-help">저장 이후 확정되는 가상 거래에 적용합니다. 잔액 알림은 기준 이상에서 미만으로 내려가는 순간에만 발생합니다. 앱 알림을 끄면 발생 이력만 보존합니다.</p><div class="buttons"><button class="primary">${d.id?'알림 조건 변경 저장':'알림 조건 저장'}</button>${editingAlert?btn('편집 닫기','alert-editor-close'):''}</div></form>`)+panel('저장한 맞춤 알림',cards||'<p class="muted">저장한 알림이 없습니다.</p>')+panel('최근 발생 이력',alertData.events.length?alertData.events.map(e=>`<article class="history-entry"><strong>${esc(e.name)}</strong>${row('발생 계좌',esc(e.account?.name||checkingName(e.accountId)))}<p>${esc(e.text)}</p><small>${date(e.at)} · ${e.noticeCreated?'앱 알림 생성':'앱 알림 꺼짐 · 발생 기록만 저장'}</small></article>`).join(''):'<p class="muted">알림 조건에 해당하는 새 거래가 없습니다.</p>');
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
      <div class="buttons">${btn('계약 상세·납입 일정','savings-detail:'+account.id)}${btn(installment?'적금 증명서 발급':'예금 증명서 발급','deposit-certificate:'+account.id)}</div></article>`;
  }).join('');
  return panel('나의 가상 예·적금',row('연결 계좌와 예·적금 원금 합계',won(d.totalAssets))+row('운용 중인 예금 원금',won(d.termPrincipal))+row('운용 중인 적금 원금',won(d.installmentPrincipal))+(rows||`<div class="empty-state">${icon('account')}<p>가입한 가상 예금이 없습니다.</p><span>상품별 기간과 금리를 비교한 뒤 가입 내용을 확인할 수 있어요.</span></div>`)+`<div class="buttons">${btn('가상 예금 상품 비교','page:예금 상품')}</div>`)+(pending?.type==='savings-close'?savingsApproval():'');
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
    ${d.sourceAccount?row('가입 당시 출금 계좌',esc(d.sourceAccount.name)+' · '+esc(d.sourceAccount.number)):''}
    ${d.linkedAccount?row('현재 납입·지급 계좌',esc(d.linkedAccount.name)+' · '+esc(d.linkedAccount.number)):''}
    ${row('계약 버전 / 예금 기록 버전','v'+esc(d.contract.version)+' / v'+esc(d.revision))}${payout}
    <div class="buttons">${btn('계좌로 돌아가기','page:계좌')}${btn('인쇄·PDF 저장','print')}</div></section>`;
}
function savingsApproval(){
  const p=pending;
  if(!p||!['savings-open','savings-close','chat-savings-open'].includes(p.type))return '';
  const open=p.type!=='savings-close';
  return panel(open?'예금 가입 내용을 확인해 주세요':'중도 해지 영향을 확인해 주세요',row('가상 상품',esc(p.contract?.name||p.name))+transferMetadata(p)+row(open&&p.contract.kind==='installment'?'월 납입액 (가입 시 첫 납입)':'원금',won(open?p.amount:p.principal))+(open?row('모의 만기일',esc(p.maturityDate))+row('가입 시 연 금리',rate(p.contract.annualBps))+completionBonus(p.contract)+bonusInterestEstimate(p)+row(p.contract.kind==='installment'?'전 회차 납입 시 예상 이자':'만기 예상 이자',won(p.estimatedInterest))+row('가입 후 입출금 잔액',won(p.balance-p.amount)):row('중도 해지 연 금리',rate(p.appliedBps))+row('경과 일수',p.days+'일')+row('지급 이자',won(p.interest))+row('원금·이자 지급 합계',won(p.payout))+row('지급 후 입출금 잔액',won(p.balance+p.payout)))+`<p class="form-help">${esc(p.convention)}${!open?' 중도 해지하면 가입 시 금리보다 낮은 중도 해지 금리를 적용합니다.':''}</p><div class="buttons">${btn(open?'가상 예금 가입 확정':'가상 예금 해지 확정',(open?'savings-open':'savings-close')+'-confirm',true)}${btn('미리보기 닫기','dismiss-preview')}</div>`);
}
function savingsChatRows(p){
  return productVersionInfo(p.contract)+transferMetadata(p)+row('가입 상품',esc(p.contract.name))+row(p.contract.kind==='installment'?'매달 납입액·첫 출금':'가입 원금',won(p.amount))+row('모의 만기일',esc(p.maturityDate))+row('기본 연 금리',rate(p.contract.annualBps))+completionBonus(p.contract)+bonusInterestEstimate(p)+row('만기 유지·전 회차 납입 시 예상 이자',won(p.estimatedInterest))+`<p class="form-help">${esc(p.convention)}</p>`;
}
const options=(values,selected)=>Object.entries(values).map(([value,label])=>`<option value="${esc(value)}" ${value===selected?'selected':''}>${esc(label)}</option>`).join('');
function productButtons(product){
  const saved=(productData?.favorites||state.preferences.productFavorites||[]).includes(product.id);
  return `<div class="buttons">${page==='상품 상세'?'':btn('상품 자세히','product-detail:'+product.id)}${btn(productCompareIds.includes(product.id)?'비교에서 빼기':'비교 담기','product-select:'+product.id)}<button type="button" data-action="product-favorite:${product.id}" aria-pressed="${saved}">${saved?'관심상품 해제':'관심상품 저장'}</button></div>`;
}
function renderProductDestination(){
  render();
  window.scrollTo({top:0,left:0,behavior:'instant'});
  const title=main.querySelector('h1');
  if(title){title.tabIndex=-1;title.focus({preventScroll:true});}
}
function transferLimitRows(p){
  return row('현재 1회·하루 한도',won(p.previous.perTransfer)+' / '+won(p.previous.daily))+row('변경할 1회 한도',won(p.perTransfer))+row('변경할 하루 한도',won(p.daily))+row('모의 날짜 즉시 이체 사용',won(p.usedToday))+`<p>가상 즉시 이체에만 적용하며 예약·반복 이체는 기존 예약 조건을 따릅니다.</p>`;
}
function transferLimitApproval(p){
  return panel('즉시 이체 한도 변경 확인',transferLimitRows(p)+`<div class="buttons">${btn('즉시 이체 한도 변경 확정','transfer-limit-confirm',true)}${btn('미리보기 닫기','dismiss-preview')}</div>`);
}
function accountOverviewPage(){
  const a=state.accountOverview;
  return heading('입출금계좌 상세')+btn('계좌 목록으로','page:계좌')+`<div class="product-detail-columns"><section><h2>${esc(a.accountAlias)}</h2>${row('예금주·시연 계정',esc(a.ownerName))}${row('시연 계좌번호',esc(a.demoAccountNumber))}${btn('시연 계좌번호 복사','account-copy')}${row('가상 원화 잔액',won(a.balance))}${row('모의 기준일',esc(a.clockDate))}<form data-form="account-alias"><label>계좌 표시 이름<input name="accountAlias" maxlength="40" required value="${esc(a.accountAlias)}"></label><button>계좌 표시 이름 저장</button></form>${btn('통합 거래내역','page:계좌')}${btn('잔액증명서 발급','balance-statement')}</section><section><h2>가상 즉시 이체 한도</h2>${row('현재 1회 한도',won(a.limits.perTransfer))}${row('현재 하루 한도',won(a.limits.daily))}${row('오늘 즉시 이체 사용',won(a.instantTransferredToday))}${row('오늘 남은 한도',won(a.instantRemainingToday))}<form data-form="transfer-limits"><label>변경할 1회 한도 (원)<input name="perTransfer" type="number" min="1" max="100000000" step="1" required value="${a.limits.perTransfer}"></label><label>변경할 하루 한도 (원)<input name="daily" type="number" min="1" max="100000000" step="1" required value="${a.limits.daily}"></label><button>즉시 이체 한도 미리보기</button></form><p class="form-help">${esc(a.notice)}</p></section></div>`+
    (pending?.type==='transfer-limit'?transferLimitApproval(pending):'')+panel('이체 한도 변경 기록',a.limitChanges.length?a.limitChanges.slice().reverse().map(c=>row(date(c.at),'1회 '+won(c.after.perTransfer)+' / 하루 '+won(c.after.daily))).join(''):'<p class="muted">변경 기록이 없습니다.</p>');
}
function transferMetadata(p){
  return (p.sourceAccount?row('출금 계좌',esc(p.sourceAccount.name)+' · '+esc(p.sourceAccount.number)):'')+(p.payeeSnapshot?.bankName?row('저장한 시연 은행·계좌',esc(p.payeeSnapshot.bankName)+' · '+esc(p.payeeSnapshot.accountNumber)):'')+(p.senderName?row('보내는 분 표시',esc(p.senderName)):'')+(p.memo?row('이체 메모',esc(p.memo)):'');
}
function cardProductRows(p){
  return row('현재 가상 상품',esc(p.previousProduct.name)+' · v'+p.previousProduct.version)+row('신규 적용 조건','v'+p.productContract.version+' · '+esc(p.productContract.effectiveDate||'초기 시연 조건'))+row('변경할 가상 상품',esc(p.productContract.name))+row('연회비','0원')+row('할인율',rate(p.productContract.rateBps))+row('월 할인 한도',won(p.productContract.monthlyCap))+`<p>기존 가상 체크카드에 상품을 적용하며, 과거 결제의 조건·할인과 월 사용 한도는 보존합니다. 실물 카드 발급은 하지 않습니다.</p>`;
}
function cardIssueRows(p){
  return row('발급 상품',esc(p.productContract.name))+row('연회비','0원')+
    '<p>확정하면 새 시연 카드번호가 발급되고 현재 카드가 교체됩니다. 연결 계좌, 과거 결제와 할인 내역은 유지됩니다.</p>';
}
function cardProductApproval(p){
  if(p.type==='card-issue')return panel('새 가상 체크카드 발급 확인',cardIssueRows(p)+
    '<div class="buttons">'+btn('가상 체크카드 발급 확정','card-issue-confirm',true)+btn('미리보기 닫기','dismiss-preview')+'</div>');
  return panel('카드 상품 변경 내용을 확인해 주세요',cardProductRows(p)+`<div class="buttons">${btn('가상 카드 상품 변경 확정','card-product-confirm',true)}${btn('미리보기 닫기','dismiss-preview')}</div>`);
}
function cardProductsPage(){
  if(!cardProductsData)return heading('가상 체크카드 상품');
  const d=cardProductsData;
  return heading('가상 체크카드 상품')+`<div class="buttons">${btn('나의 카드로 돌아가기','page:카드')}${btn('예금·적금 상품몰','page:상품몰')}</div><section class="mall-hero"><div><span class="status-tag">온결 가상 카드 4종</span><h2>자주 쓰는 곳에서<br>혜택을 확인하세요.</h2><p>연회비와 전월 실적 조건 없이, 업종별 즉시 할인을 비교하세요.</p></div><div class="mall-hero-summary"><strong>${won(state.card.benefits.totalDiscount)}</strong><span>이번 모의 달 취소 제외 할인 합계</span></div></section>`+
    (['card-product','card-issue'].includes(pending?.type)?cardProductApproval(pending):'')+
    `<div class="mall-grid">${d.products.map(p=>`<article class="bank-product" data-card-product-id="${esc(p.id)}"><span class="product-kind">가상 체크카드 · 연회비 0원</span><h2>${esc(p.name)}</h2>${productVersionInfo(p)}<p>${esc(p.summary)}</p>${row('할인율',rate(p.rateBps))}${row('월 할인 한도',won(p.monthlyCap))}${row('대상 업종',p.categories.map(c=>cardCategories[c]).join(' · ')||'별도 할인 없음')}${row('할인 대상 최소 결제',won(p.minimumPayment))}<details><summary>상세 조건 보기</summary>${p.terms.map(t=>`<p>${esc(t)}</p>`).join('')}<small>${esc(p.documentId)}</small></details><form data-form="card-benefit" data-product="${esc(p.id)}"><label>예상 결제금액 (원)<input name="amount" type="number" min="1" max="100000000" step="1" required></label><label>가맹점 분류<select name="category">${options(cardCategories,'food')}</select></label><button>이 카드 혜택 계산</button></form>${cardBenefitQuote?.product.id===p.id?`<div class="product-estimate">${row('가상 결제금액',won(cardBenefitQuote.grossAmount))}${row('예상 즉시 할인',won(cardBenefitQuote.discountAmount))}${row('실제 출금 예상',won(cardBenefitQuote.netAmount))}<p>${esc(cardBenefitQuote.benefitReason)} · 조회·계산만 하며 결제하지 않습니다.</p></div>`:''}${!p.availableForNew?'<p class="product-unavailable">현재 신규 적용 중지</p>':p.id===state.card.benefits.product.id&&p.version===state.card.benefits.product.version?'<p class="product-eligible">현재 이용 중인 상품</p>':btn('가상 체크카드 발급 미리보기','card-issue-preview:'+p.id,true)+btn('이 카드로 변경 미리보기','card-product-preview:'+p.id)}</article>`).join('')}</div><p class="form-help">${esc(d.notice)}</p>`;
}
function productCard(product){
  return `<article class="bank-product" data-product-id="${esc(product.id)}"><div><span class="product-kind">${product.kind==='installment'?'매월 모으는 적금':'목돈을 맡기는 예금'} · ${product.months}개월</span><h2>${esc(product.name)}</h2>${productVersionInfo(product)}<p>${esc(product.summary)}</p></div><div class="product-rate-block"><span>조건 충족 시 최고 연</span><strong>${rate(product.maximumAnnualBps)}</strong><small>기본 연 ${rate(product.annualBps)}${product.completionBonusBps?' · 완납 우대 포함':''}</small></div>${row(product.kind==='installment'?'월 납입액':'가입 금액',won(product.minimum)+' ~ '+won(product.maximum))}${productButtons(product)}</article>`;
}
function productMall(){
  const d=productData;
  if(!d)return heading('금융상품몰')+panel('상품 불러오기','<p>상품을 불러오고 있습니다.</p>');
  const f=productFilters;
  return heading('금융상품몰')+`<section class="mall-hero"><div><span class="status-tag">온결의 가상 금융상품</span><h2>지금의 여유부터<br>내일의 목표까지.</h2><p>목돈은 예금으로, 매달 저축은 적금으로.<br>조건과 예상 이자를 확인하고 나에게 맞게 선택하세요.</p></div><div class="mall-hero-summary"><strong>12가지</strong><span>1~24개월의 가상 예·적금</span>${btn('나의 가입 상품','page:계좌')}${btn('체크카드 상품 4종','page:카드 상품')}</div></section>`+
    `<section class="product-search"><h2>나에게 맞는 상품 찾기</h2><form data-form="product-search"><div class="form-grid"><label>상품명·목적<input name="query" maxlength="80" value="${esc(f.query||'')}" placeholder="여행, 첫걸음, 목돈"></label><label>상품 종류<select name="kind">${options({all:'예금·적금 전체',deposit:'목돈 예금',installment:'매월 적금'},f.kind||'all')}</select></label><label>가입 기간<select name="months"><option value="">전체 기간</option>${[1,3,6,12,24].map(n=>`<option value="${n}" ${f.months===n?'selected':''}>${n}개월</option>`).join('')}</select></label><label>저축 목적<select name="goal"><option value="">전체 목적</option>${['목돈','단기','장기','여행','습관'].map(g=>`<option ${f.goal===g?'selected':''}>${g}</option>`).join('')}</select></label><label>가입액·월 납입액 (선택)<input name="amount" type="number" min="1" max="100000000" step="1" value="${f.amount||''}" placeholder="200000"></label><label>정렬<select name="sort">${options({recommended:'기본 순서',rate:'조건 충족 최고 금리순','base-rate':'기본 금리순',term:'짧은 기간순'},f.sort||'recommended')}</select></label></div><label>우대조건<select name="benefit">${options({all:'전체 상품',none:'우대조건 없는 상품',bonus:'완납 우대 상품'},f.benefit||'all')}</select></label><label class="product-consent"><input type="checkbox" name="favoritesOnly" ${f.favoritesOnly?'checked':''}>관심상품만 보기</label><div class="buttons"><button class="primary">상품 찾기</button>${btn('검색 조건 초기화','product-reset')}</div></form></section>`+
    `<div class="section-heading"><h2>조회 상품 ${d.total}개</h2><span>가상 금리 · 모의 기준일 ${esc(d.clockDate)}</span></div><p class="form-help">${esc(d.sortBasis)}</p><div class="mall-grid">${d.products.map(productCard).join('')||'<section class="empty-state"><h2>조건에 맞는 상품이 없습니다.</h2><p>검색 조건을 줄이거나 관심상품을 먼저 저장해 보세요.</p></section>'}</div>`+
    `<section class="product-compare-dock"><div><strong>비교할 상품 ${productCompareIds.length}/3</strong><p>최대 세 상품의 금리·기간·납입 방식·예상 이자를 비교합니다.</p></div><div class="buttons">${btn('선택한 상품 비교','product-compare',true)}${btn('비교 선택 비우기','product-clear')}</div></section><p class="form-help">${esc(d.disclaimer)}</p>`;
}
function productEstimate(q){
  if(!q)return '';
  return `<div class="product-estimate" aria-label="상품 이자 계산 결과"><h3>서버에서 계산한 예상 금액</h3>${row('상품',esc(q.product.name))}${row('모의 만기일',esc(q.maturityDate))}${row('총 납입 원금',won(q.totalPrincipal))}${row('기본 금리 예상 이자',won(q.baseInterest))}${row('우대조건 충족 시 추가 이자',won(q.bonusInterest))}${row('최고 금리 예상 이자',won(q.maximumInterest))}${row('조건 충족 시 원금·이자 합계',won(q.maximumPayout))}<p>${esc(q.assumption)} · 세금·수수료 제외</p>${q.early?`<h3>${q.early.days}일 뒤 중도 해지 가정</h3>${row('그때까지 납입한 원금',won(q.early.principal))}${row('중도 해지 이자',won(q.early.interest))}${row('지급 합계',won(q.early.payout))}<p>중도 해지는 우대금리를 적용하지 않습니다.</p>`:''}${q.eligibility.canOpen?'<p class="product-eligible">현재 잔액과 가입 개수로 첫 가입이 가능합니다. 최종 가입 때 다시 확인합니다.</p>':`<p class="advice-proof-warning">${q.eligibility.reasons.map(esc).join(' ')}</p>`}</div>`;
}
function productDetailPage(){
  const d=productDetail;
  if(!d)return heading('상품 상세');
  const p=d.product,installment=p.kind==='installment';
  return heading(esc(p.name))+productVersionInfo(p)+`<div class="buttons">${btn('상품몰로 돌아가기','page:상품몰')}${btn('이 상품 AI에게 질문','product-chat:'+p.id)}</div>`+
    `<section class="product-detail-banner"><span class="status-tag">${installment?'매월 정액 적금':'일시 예치 예금'} · ${esc(p.goal)}</span><h2>${esc(p.summary)}</h2><div class="product-rate-block"><span>조건 충족 시 최고 연</span><strong>${rate(p.maximumAnnualBps)}</strong><small>기본 연 ${rate(p.annualBps)} · ${p.months}개월</small></div>${productButtons(p)}</section>`+
    `<div class="product-detail-columns"><section><h2>가입 전에 확인하세요</h2>${p.terms.map((text,i)=>`<div class="product-term-item"><h3>${['가입 대상','가입 금액·기간','기본·중도 해지 금리','우대조건','납입 방식','만기 지급','이자 계산 기준','시연 상품 안내'][i]}</h3><p>${esc(text)}</p></div>`).join('')}<small>상품 설명 ${esc(p.documentId)} · 조회 ${date(d.asOf)}</small></section>`+
    `<section><h2>이자 계산·가입 준비</h2><p>계산과 미리보기만으로는 잔액이 바뀌지 않습니다.</p><form data-form="product-calculate">${savingsSourceSelect(productDraft.sourceAccountId)}<label>${installment?'매달 납입할 금액 (원)':'맡길 금액 (원)'}<input name="amount" type="number" min="${p.minimum}" max="${p.maximum}" required step="1" value="${productDraft.amount||''}" placeholder="${Math.max(p.minimum,100000)}"></label><label>중도 해지 비교 일수 (선택)<input name="earlyDays" type="number" min="0" max="800" step="1" value="${productDraft.earlyDays??''}" placeholder="30"></label><button>예상 이자 계산</button></form>${productEstimate(productCalculation)}<form data-form="product-join">${savingsSourceSelect(productDraft.sourceAccountId)}<label>${installment?'가입할 월 납입액 (원)':'가입할 금액 (원)'}<input name="amount" type="number" min="${p.minimum}" max="${p.maximum}" step="1" required value="${productDraft.amount||''}"></label><label class="product-consent"><input type="checkbox" name="terms" required ${productDraft.termsAcknowledged?'checked':''}>상품 설명과 우대·미납·중도 해지 조건을 확인했습니다.</label><button class="primary" ${!p.availableForNew?'disabled':''}>가입 내용 미리보기</button>${!p.availableForNew?'<p class="product-unavailable">현재 신규 가입을 중지한 상품입니다.</p>':''}</form><p class="form-help"><span data-funding-balance>선택한 계좌 출금 가능 잔액 ${won(state.checking.accounts.find(a=>a.id===fundingChoice('savings',productDraft.sourceAccountId))?.balance||0)}.</span> 이후 별도 확정 버튼으로 가입합니다.</p></section></div>`+(pending?.type==='savings-open'?savingsApproval():'');
}
function productComparePage(){
  if(!productComparison)return heading('상품 비교');
  const d=productComparison;
  return heading('상품 나란히 비교')+btn('상품몰로 돌아가기','page:상품몰')+`<p class="form-help">같은 입력 금액도 예금은 일시 가입액, 적금은 월 납입액입니다. 총 납입 원금과 예치 기간을 함께 비교하세요.</p><form data-form="product-compare-calculate"><label>예금 가입액·적금 월 납입액 (원)<input name="amount" type="number" min="1" max="100000000" step="1" required></label><button>같은 입력 금액으로 계산</button></form><div class="mall-grid compare-grid">${d.products.map((p,i)=>`<section><span class="product-kind">${p.kind==='installment'?'매월 적금':'목돈 예금'}</span><h2>${esc(p.name)}</h2>${row('기간',p.months+'개월')}${row('기본 연 금리',rate(p.annualBps))}${row('조건 충족 시 최고 연 금리',rate(p.maximumAnnualBps))}${row('중도 해지 연 금리',rate(p.earlyBps))}${row('가입·월 납입 범위',won(p.minimum)+' ~ '+won(p.maximum))}<p>${esc(p.terms[3])}</p>${productEstimate(d.calculations[i])}${btn('이 상품 자세히','product-detail:'+p.id)}</section>`).join('')}</div><p class="form-help">${esc(d.disclaimer)}</p>`;
}
function chatProducts(message){
  return (message.products?.length?`<div class="chat-product-list">${message.products.map(p=>`<article><strong>${esc(p.name)}</strong><p>${p.months}개월 · 기본 연 ${rate(p.annualBps)} / 최고 연 ${rate(p.maximumAnnualBps)}</p>${btn('상품 자세히 보기','product-detail:'+p.id)}</article>`).join('')}</div>`:'')+
    (message.scheduleItems?.length?`<div class="chat-product-list">${message.scheduleItems.map((item,index)=>`<article><strong>${index+1}번 · ${esc(item.recipient)}</strong><p>${esc(item.scheduledDate)} · ${won(item.amount)} · ${esc(item.status)}</p>${btn('예약 상세 보기','schedule-detail:'+item.id)}</article>`).join('')}</div>`:'')+
    (message.savingsContracts?.length?`<div class="chat-product-list">${message.savingsContracts.map(a=>`<article><strong>${esc(a.nickname||a.contract.name)}</strong><p>${esc(a.status)} · 만기 ${esc(a.maturityDate)}</p>${btn('계약·납입 일정 보기','savings-detail:'+a.id)}</article>`).join('')}</div>`:'')+
    (message.cardProducts?.length?`<div class="chat-product-list">${message.cardProducts.map(p=>`<article><strong>${esc(p.name)}</strong><p>${esc(p.summary)}</p>${btn('카드 상품 보기','card-product-view:'+p.id)}</article>`).join('')}</div>`:'');
}
function savingsLinkSection(d){
  const a=d.account,draft=pending?.type==='everyday'&&pending.operation==='savings-link-confirm'&&pending.depositId===a.id?pending:null;
  const history=d.linkChanges||[];
  const form=a.status==='운용 중'?`<form data-form="everyday-savings-link" data-id="${esc(a.id)}" data-revision="${a.revision}"><label>새 납입·지급 계좌<select name="accountId" required>${checkingOptions(draft?.sourceAccount.id||d.fundingAccountId)}</select></label><label>연결 계좌 변경 사유<input name="reason" maxlength="240" required value="${esc(draft?.reason||'')}"></label><button>예·적금 연결 변경 미리보기</button></form>`:'<p class="muted">지급을 완료한 계약의 연결 계좌는 변경할 수 없습니다.</p>';
  return panel('예·적금 연결 계좌 관리',row('현재 납입·지급 계좌',esc(d.sourceAccount.name)+' · '+esc(d.sourceAccount.number))+
    row('가입 당시 출금 계좌',esc(d.originalFundingAccount?.name||'기존 연결 계좌'))+`<p class="form-help">${esc(d.linkNotice)}</p>`+form)+
    (draft?everydayApproval(draft):'')+panel('연결 계좌 변경 이력',history.length?`<details><summary>전체 변경 ${history.length}건 보기</summary>${history.map(h=>`<article class="everyday-history">${row('변경 기준일',esc(h.mockDate))}${row('이전 계좌',esc(h.previousAccount.name)+' · '+esc(h.previousAccount.number))}${row('변경한 계좌',esc(h.account.name)+' · '+esc(h.account.number))}${row('사유',esc(h.reason))}<small>${date(h.at)}</small></article>`).join('')}</details>`:'<p class="muted">연결 계좌 변경 이력이 없습니다.</p>');
}
function savingsDetailPage(){
  if(!savingsDetail)return heading('예·적금 계약 상세');
  const d=savingsDetail,a=d.account,installment=Array.isArray(a.payments);
  return heading('예·적금 계약 상세')+btn('계좌로 돌아가기','page:계좌')+`<div class="product-detail-columns"><section><span class="status-tag">${esc(a.status)}</span><h2>${esc(a.nickname||a.contract.name)}</h2>${row('가입 당시 상품',esc(a.contract.name))}${row('가상 계약 ID',esc(a.id))}${row('가입일·만기일',esc(a.openedDate)+' / '+esc(a.maturityDate))}${row('현재 납입 원금',won(a.principal))}${row('가입 당시 기본 연 금리',rate(a.contract.annualBps))}${completionBonus(a.contract)}${row('출금·만기 지급 계좌',esc(d.fundingAccount))}${row('자동 재예치','사용 안 함')}${installment?row('완료·미납 회차',d.paidOccurrences+'회 완료 / '+d.missedOccurrences+'회 미납'):''}${d.nextPayment?row('다음 자동 납입',esc(d.nextPayment.date)+' · '+won(d.nextPayment.plannedAmount)):''}<form data-form="savings-nickname"><label>계좌 별명<input name="nickname" maxlength="40" value="${esc(a.nickname||'')}" placeholder="예: 여름 여행 준비"></label><button>계좌 별명 저장</button></form><p class="form-help">별명은 표시용이며 가입 당시 상품명과 거래 원본은 유지합니다.</p></section><section><h2>${a.status==='운용 중'?'오늘 해지할 때의 예상 지급':'실제 지급 기록'}</h2>${row('계산·지급 기준일',esc(d.currentPayout.payoutDate))}${row('적용 연 금리',rate(d.currentPayout.appliedBps))}${row('원금',won(d.currentPayout.principal))}${row('이자',won(d.currentPayout.interest))}${row('원금·이자 지급 합계',won(d.currentPayout.payout))}${a.status==='운용 중'?`<p>조회만으로 해지되지 않습니다. 해지는 별도 미리보기와 확정이 필요합니다.</p>${btn('중도 해지 미리보기','savings-close-preview:'+a.id)}`:''}${btn('예·적금 증명서 발급','deposit-certificate:'+a.id)}<p class="form-help">${esc(a.convention)}</p></section></div>`+
    (installment?panel('전체 납입 일정',`<p>${esc(d.scheduleNotice)}</p><ol class="payment-schedule">${d.schedule.map(p=>`<li><strong>${p.occurrence}회차 · ${esc(p.date)}</strong><span>${esc(p.status)}</span><span>예정 ${won(p.plannedAmount)} / 실제 ${p.amount===null?'미실행':won(p.amount)}</span></li>`).join('')}</ol>`):'')+(pending?.type==='savings-close'?savingsApproval():'')+savingsLinkSection(d);
}
function savingsPage(installment=false){
  const products=installment?state.savings.installmentProducts:state.savings.products;
  const convention=installment?state.savings.installmentConvention:state.savings.convention;
  return heading(installment?'가상 정기 적금':'가상 예금 상품')+`<div class="product-intro"><span class="status-tag">시연 상품 · 가상 금리</span><h2>목표에 맞는 기간으로<br>차곡차곡 모아보세요.</h2><p>${installment?'등록한 금액을 매달 납입하고 모의 만기에 원금과 이자를 돌려받습니다.':'가입금은 입출금계좌에서 옮기고, 모의 만기에 원금과 이자를 돌려받습니다.'}</p></div>`+(pending?.type==='savings-open'?savingsApproval():'')+`<div class="product-grid">${products.map(product=>panel(esc(product.name),`<p class="product-term">${product.months}개월 · 단리</p><strong class="product-rate">연 ${rate(product.annualBps)}</strong>${row(installment?'월 납입액':'가입 금액',won(product.minimum)+' ~ '+won(product.maximum))}${row('중도 해지 시', '연 '+rate(product.earlyBps))}${completionBonus(product)}<form data-form="savings-open" data-product="${esc(product.id)}">${savingsSourceSelect()}<label>${installment?'매달 납입할 금액 (원)':'가입할 금액 (원)'}<input name="amount" type="number" min="${product.minimum}" max="${product.maximum}" step="1" required placeholder="100000"></label><button class="primary">${esc(product.name)} 가입 미리보기</button></form>`)).join('')}</div><p class="form-help">${esc(convention)} 실제 금융상품의 금리나 가입 조건을 나타내지 않습니다.</p>`+savingsAccounts();
}
function settingsPage(){
  const p=state.preferences;
  return heading('설정')+securityPanel()+recipientProtectionPanel()+panel('계좌 표시와 앱 알림',`<form data-form="preferences"><label>화면에 표시할 계좌 별칭<input name="accountAlias" required maxlength="40" value="${esc(p.accountAlias)}"></label><label class="toggle-label"><input name="notifications" type="checkbox" ${p.notifications?'checked':''}> 이후 가상 업무의 앱 알림 받기</label><p class="muted">별칭은 화면 표시에 사용합니다. 발급 문서의 계좌명과 원장은 유지됩니다. 알림을 꺼도 이미 저장된 알림은 남습니다.</p><button class="primary">설정 저장</button></form>`)+panel('시연 로그인 이력',btn('로그인 이력 조회','login-history')+(loginHistory?loginHistory.logins.map(e=>row(esc(e.result),date(e.at))).join('')+(loginHistory.olderOmitted?'<p class="muted">최근 50건을 표시합니다.</p>':''):'<p class="muted">현재 시연 계정의 성공한 로그인 시각을 조회할 수 있습니다.</p>'))+(p.changes?.length?panel('설정 변경 기록',`<details><summary>최근 ${p.changes.length}건</summary>${[...p.changes].reverse().map(c=>`<div class="history-entry">${row(date(c.at),c.after.notifications?'알림 켬':'알림 끔')}<p>${esc(c.before.accountAlias)} → ${esc(c.after.accountAlias)}</p></div>`).join('')}</details>`):'');
}
let securitySessions, revokeSessionId, revokeAllPrompt=false;
function securityPanel(){
  return panel('보안 센터',btn('활성 세션 조회','security-sessions')+
    (securitySessions?securitySessions.map(s=>row(s.current?'현재 세션':'다른 세션',date(s.expiresAtMs)+' 만료 · 세션 '+esc(s.id.slice(-8))+
      (s.current?'':s.id===revokeSessionId?btn('이 세션 종료 확정','security-revoke-session:'+s.id,true)+btn('취소','security-session-cancel'):btn('이 세션 종료','security-session-prompt:'+s.id)))).join(''):'')+
    (revokeAllPrompt?'<p>현재 접속을 포함해 이 계정의 모든 세션을 종료합니다.</p>'+btn('모든 세션 종료 확정','security-revoke-all',true)+btn('취소','security-cancel'):btn('모든 세션 종료','security-prompt')));
}
function retailApproval(operation){
  return pending?.type==='everyday'&&pending.operation===operation?everydayApproval(pending):'';
}
function cardControlsPanel(settings){
  return panel('카드 사용 제어',`<form data-form="everyday-card-controls">
    <label><input type="checkbox" name="online" ${settings.online?'checked':''}> 온라인 결제 허용</label>
    <label><input type="checkbox" name="overseas" ${settings.overseas?'checked':''}> 해외 결제 허용</label>
    <label>1회 결제 한도 (원)<input name="perPayment" type="number" min="1" max="10000000" value="${settings.perPayment}" required></label>
    <button>카드 사용 제어 미리보기</button></form>`)+retailApproval('card-controls-confirm');
}
function extraCardsPanel(cards){
  const fields=(name='',accountId,limit='')=>`<label>추가 카드 이름<input name="name" maxlength="40" value="${esc(name)}" required></label>
    <label>추가 카드 출금 계좌<select name="accountId">${checkingOptions(accountId)}</select></label>
    <label>추가 카드 1회 한도<input name="limit" type="number" min="1" max="100000000" value="${esc(limit)}" required></label>`;
  const items=cards.map(card=>`<details data-extra-card-id="${esc(card.id)}"><summary>${esc(card.name)} · ${esc(card.number)} · ${card.status==='해지 완료'?'해지 완료':card.locked?'잠금':'이용 가능'}</summary>
    ${card.status==='해지 완료'?row('해지 모의 날짜',esc(card.closedMockDate))+row('해지 사유',esc(card.closeReason))+'<p>기존 결제·취소·환급 이력은 보존합니다. 해지된 카드로 새 결제나 설정 변경은 할 수 없습니다.</p>':`
    <form data-form="everyday-extra-card-update" data-id="${esc(card.id)}">${fields(card.name,card.accountId,card.limit)}
      <label><input name="locked" type="checkbox" ${card.locked?'checked':''}> 이 카드 잠금</label><button>카드 설정 미리보기</button></form>
    <form data-form="everyday-extra-card-pay" data-id="${esc(card.id)}"><label>추가 카드 가맹점<input name="merchant" maxlength="40" required></label>
      <label>추가 카드 결제 금액<input name="amount" type="number" min="1" max="100000000" required></label><button>추가 카드 결제 미리보기</button></form>
    <form data-form="everyday-extra-card-close" data-id="${esc(card.id)}"><label>추가 카드 해지 사유<input name="reason" maxlength="240" required></label><p>해지만으로 기존 결제는 취소되지 않습니다. 기존 취소·환급은 원 결제의 출금 계좌로 돌아갑니다.</p><button>추가 카드 해지 미리보기</button></form>`}</details>`).join('');
  return panel('추가 체크카드 관리',items+`<form data-form="everyday-extra-card-open">${fields()}<button>추가 카드 발급 미리보기</button></form>`)+
    ['extra-card-open-confirm','extra-card-update-confirm','extra-card-pay-confirm','extra-card-close-confirm'].map(retailApproval).join('');
}
function internalSchedulePanel(){
  return panel('계좌번호로 예약·반복 이체',`<form data-form="everyday-internal-schedule">
    <label>예약 출금 계좌<select name="sourceAccountId">${checkingOptions()}</select></label>
    <label>예약 수취 계좌번호<input name="accountNumber" maxlength="38" required></label>
    <label>회차별 금액<input name="amount" type="number" min="1" max="100000000" required></label>
    <label>첫 실행일<input name="firstDate" type="date" required></label>
    <label>월별 실행 횟수<input name="runs" type="number" min="1" max="12" value="1" required></label>
    <button>내부 예약 미리보기</button></form>`)+retailApproval('internal-schedule-confirm');
}
function recipientProtectionPanel(){
  return panel('신규 수취인 보호',row('보호 설정',state.internalProtectionEnabled?'사용 중':'꺼짐')+
    btn(state.internalProtectionEnabled?'보호 끄기 미리보기':'보호 켜기 미리보기','everyday-protection')+
    `<form data-form="everyday-internal-recipient-trust"><label>확인할 시연 계좌번호<input name="accountNumber" maxlength="38" required></label>
    <label>저장한 수취인 (선택)<select name="payeeId"><option value="">직접 계좌번호 입력</option>${state.payees.filter(p=>p.accountNumber).map(p=>`<option value="${esc(p.id)}">${esc(p.alias||p.name)}</option>`).join('')}</select></label>
    <button>수취인 확인 미리보기</button></form>`)+['internal-protection-confirm','internal-recipient-trust-confirm'].map(retailApproval).join('');
}
function disputeDetails(t){
  return t.cardDispute?row('이의제기 결제',esc(t.cardDispute.merchant)+' · '+won(t.cardDispute.amount))+row('접수 사유',esc(t.cardDispute.reason))+
    (t.cardDispute.outcome?row('직원 검토 결과',esc(t.cardDispute.outcome)):''):'';
}
function disputeRefund(t){
  const dispute=t.cardDispute;
  if(!dispute)return '';
  if(dispute.refund)return row('가상 환급 완료',won(dispute.refund.amount)+' · '+date(dispute.refund.at));
  return role!=='personal'&&dispute.outcome==='결제 이상 의심'?
    btn('이의제기 환급 미리보기','everyday-preview:dispute-refund|'+t.id)+
    (pending?.ticketId===t.id?retailApproval('dispute-refund-confirm'):''):'';
}
function disputeForm(payment){
  const ticket=state.tickets.find(t=>t.cardDispute?.paymentId===payment.id);
  if(ticket)return row('이의제기 진행 상태',esc(ticket.status)+' '+btn('문의 화면 열기','page:고객 문의'));
  return `<details><summary>이 결제에 이의제기</summary><p class="document-id">결제 ID ${esc(payment.id)}</p><form data-form="everyday-card-dispute" data-id="${esc(payment.id)}">
    <label>이의제기 사유<textarea name="reason" maxlength="300" required></textarea></label>
    <button>이의제기 미리보기</button></form></details>`;
}
async function loadFinancialCalendar(month=calendarMonth){
  try{financialCalendar=await api('financial-calendar',{month:month??null});}
  catch(error){
    if(!month||error.status!==400)throw error;
    financialCalendar=await api('financial-calendar');
  }
  calendarMonth=financialCalendar.month;
  if(!financialCalendar.days.some(d=>d.date===calendarDay&&!d.isPast))calendarDay=(financialCalendar.days.find(d=>d.count)||financialCalendar.days.find(d=>!d.isPast)).date;
  calendarVisibleCount=20;
}
function financialCalendarPage(){
  const d=financialCalendar;if(!d)return heading('예정 거래 달력');
  const selected=d.days.find(day=>day.date===calendarDay)||d.days[0],labels=['일','월','화','수','목','금','토'];
  const cells=Array.from({length:d.firstWeekday},()=>'<td aria-hidden="true"></td>');
  for(const day of d.days)cells.push(`<td><button type="button" class="calendar-day ${day.isToday?'is-today':''} ${day.count?'has-events':''}" data-action="calendar-day:${day.date}" aria-label="${day.date} · 예정 ${day.count}건 · 잔액 부족 예상 ${day.insufficientCount}건" aria-pressed="${day.date===calendarDay}" ${day.isPast?'disabled':''}><span class="calendar-date">${day.day}</span>${day.isToday?'<small>오늘</small>':''}${day.count?`<span class="calendar-count">${day.count>99?'99+':day.count}건</span>`:''}${day.insufficientCount?'<span class="calendar-warning" aria-hidden="true">!</span>':''}</button></td>`);
  while(cells.length%7)cells.push('<td aria-hidden="true"></td>');
  const weeks=Array.from({length:cells.length/7},(_,i)=>'<tr>'+cells.slice(i*7,i*7+7).join('')+'</tr>').join('');
  const entries=selected.events.slice(0,calendarVisibleCount).map((e,index)=>`<article class="forecast-entry" id="calendar-entry-${index}" tabindex="-1">${row(esc(e.name),`${e.direction==='credit'?'+':'−'}${won(e.amount)}`)}<p>${esc(e.accountName)} · <span class="status-tag ${e.projectedStatus==='잔액 부족 예상'?'is-warning':''}">${esc(e.projectedStatus)}</span></p>${row('처리 후 계좌 잔액 예상',won(e.balanceAfter))}</article>`).join('');
  return heading('예정 거래 달력')+`<p class="form-help">${esc(d.notice)}</p><div class="buttons">${btn('금융 생활 요약','page:금융 생활')}${btn('예정 거래 새로 확인','calendar-refresh')}</div>`+
    `<div class="dashboard-metrics finance-metrics"><div><span>이 달 예정 출금</span><strong>${won(d.outgoingTotal)}</strong><small>실행 가능 예상 ${won(d.payableOutgoingTotal)}</small></div><div><span>이 달 예정 만기 입금</span><strong>${won(d.incomeTotal)}</strong><small>등록된 계약 기준</small></div><div><span>잔액 부족 예상</span><strong>${d.insufficientCount}건</strong><small>예정 업무 총 ${d.count}건</small></div></div>`+
    panel('날짜별 예정 업무',`<div class="calendar-months" aria-label="조회 월">${d.availableMonths.map(m=>`<button type="button" data-action="calendar-month:${m}" aria-pressed="${m===d.month}">${m.slice(0,4)}년 ${Number(m.slice(5))}월</button>`).join('')}</div><table class="finance-calendar"><caption>${esc(d.month)} 예정 거래 · 모의 기준일 ${esc(d.clockDate)}</caption><thead><tr>${labels.map(x=>`<th scope="col">${x}</th>`).join('')}</tr></thead><tbody>${weeks}</tbody></table><p class="form-help">날짜를 누르면 계좌별 출금·만기 입금과 잔액 부족 예상을 볼 수 있습니다. 지난 날짜는 완료 거래내역에서 확인하세요.</p>`)+
    panel('선택한 날짜의 예정 업무',`<h3 id="calendar-day-title" tabindex="-1">${esc(selected.date)} · ${selected.count}건</h3>${row('예정 출금 / 만기 입금',won(selected.outgoingTotal)+' / '+won(selected.incomeTotal))}${entries||'<p class="muted">이 날짜에 등록된 미래 업무가 없습니다.</p>'}${selected.events.length>calendarVisibleCount?btn('이 날짜의 예정 업무 더 보기','calendar-more'):''}`)+
    panel('조회 월말의 계좌별 예상',fundingProjectionRows(d)+row('입출금 전체 예상 합계',won(d.projectedCheckingTotal))+row('목표저축 예상 보관액',won(d.projectedGoalHeldTotal))+`<p class="form-help">${esc(d.assumption)}</p><small>조회 시점 ${date(d.asOf)} · ${esc(d.endDate)}까지 등록된 일정 반영</small>`);
}
function financialPage(){
  const d=financialData;
  if(!d)return heading('금융 생활')+panel('조회',btn('금융 요약 조회','finance-refresh'));
  const p=d.projection,max=Math.max(1,...Object.values(d.categories).map(Math.abs));
  const categories=Object.entries(d.categories).map(([name,value])=>`<div class="finance-category">${row(cardCategories[name]||esc(name),won(value))}<div class="finance-bar"><span class="${value<0?'is-credit':''}" style="width:${Math.round(Math.abs(value)/max*100)}%"></span></div></div>`).join('');
  const events=p.events.map(e=>`<div class="forecast-entry">${row(esc(e.date)+' · '+esc(e.name),won(e.amount))}<p><span class="status-tag ${e.projectedStatus==='잔액 부족 예상'?'is-warning':''}">${esc(e.projectedStatus)}</span> ${esc(checkingName(e.accountId))} · ${e.kind==='savings-maturity'?'예금·적금 만기 입금':e.kind==='savings-installment'?e.occurrence+'회차 적금 납입':e.kind==='recurring'?e.occurrence+'회차 반복':e.kind==='bill'?'예약 납부':e.kind==='goal-auto'?e.occurrence+'회차 목표 자동모으기':'1회 예약'} · 처리 후 예상 ${won(e.balanceAfter)}</p></div>`).join('');
  return heading('금융 생활')+panel('조회 조건',`<form data-form="financial-summary"><div class="form-grid"><label>은행 기록 월<select name="period"><option value="this-month" ${financialFilters.period==='this-month'?'selected':''}>이번 달</option><option value="last-month" ${financialFilters.period==='last-month'?'selected':''}>지난달</option></select></label><label>모의 예정 기간<select name="horizon">${[7,30,90].map(v=>`<option value="${v}" ${v===financialFilters.horizon?'selected':''}>다음 ${v}일</option>`).join('')}</select></label></div><button>금융 요약 조회</button></form><p class="muted">${esc(d.month)} · ${esc(d.dateBasis)} · 기록 ${d.transactionCount}건</p>`)+`<div class="dashboard-metrics finance-metrics"><div><span>가상 이체 출금</span><strong>${won(d.transferOut)}</strong><small>소비와 구분한 이체 합계</small></div><div><span>카드 승인·취소 차액</span><strong>${won(d.cardNet)}</strong><small>승인 ${won(d.cardApproved)}</small></div><div><span>카드 취소 복구</span><strong>${won(d.cardRefunded)}</strong><small>해당 월에 복구한 금액</small></div></div><div class="business-grid">`+panel('카드 분류별 차액',categories||'<p class="muted">이 달에 기록된 가상 카드 내역이 없습니다.</p>')+panel('가상 가맹점별 차액',d.merchants.length?d.merchants.map(m=>row(esc(m.name),won(m.net))).join(''):'<p class="muted">가맹점 기록이 없습니다.</p>')+'</div>'+panel('등록한 계획의 예정 잔액',row('입출금 전체 현재 합계',won(p.accountProjections.reduce((total,a)=>total+a.currentBalance,0)))+row('입출금 전체 예상 합계',won(p.projectedCheckingTotal))+row('목표저축 예상 보관액',won(p.projectedGoalHeldTotal))+fundingProjectionRows(p)+row('원래 연결 계좌 현재 잔액',won(p.currentBalance))+row('원래 연결 계좌의 다음 '+p.horizon+'일 후 예상',won(p.projectedBalance))+row('등록된 실행 대상',p.count+'건 · '+won(p.attemptedTotal))+row('실행 가능한 금액',won(p.payableTotal))+row('잔액 부족 예상',p.insufficientCount+'건')+`<p class="muted">모의 ${esc(p.clockDate)}~${esc(p.endDate)} · ${esc(p.assumption)}</p><details><summary>예정 회차 ${p.count}건 보기</summary>${events||'<p>이 기간에 등록된 계획이 없습니다.</p>'}${p.olderEventsOmitted?'<p class="muted">가까운 50건을 표시합니다. 합계에는 전체 대상이 포함됩니다.</p>':''}</details><div class="buttons">${btn('1회 예약 관리','transfer-tab:schedule')}${btn('반복 이체 관리','transfer-tab:recurring')}${btn('날짜별 예정 거래 달력','page:예정 거래 달력')}</div>`)+`<small class="muted">조회 시점 ${date(d.asOf)} · 원장 v${d.version} · 해당 월 이체·카드·납부 내역과 승인한 모의 일정 반영</small>`;
}
const cardCategories={food:'식비',transport:'교통',shopping:'쇼핑',living:'생활',other:'기타'};
function cardPage(){
  const c=state.card;
  const status=c.lost?'분실 신고':state.locked?'잠금':'이용 가능';
  const controls=row('카드 상태',`<span class="status-tag">${status}</span>`)+row('재발급',esc(c.replacement))+
    `<details><summary>시연 카드번호 확인</summary>${row('시연 카드번호',esc(c.demoCardNumber))}<p class="muted">가상 원장에서 사용하는 카드 식별번호입니다.</p></details>`+
    (!c.lost?btn(state.locked?'잠금 해제 미리보기':'잠금 미리보기','card-preview')+btn('분실 신고 미리보기','card-lost-preview'):(c.replacement!=='신청 중'?btn('재발급 신청 미리보기','card-replacement-preview'):'<p class="muted">가상 재발급 신청을 접수했습니다. 관리자 시연 처리 후 새 카드의 잠금을 해제할 수 있습니다.</p>'))+
    (pending?.type==='card'?'<p>변경 후 '+(pending.locked?'잠금':'이용 가능')+'</p>'+btn('카드 상태 변경 확정','card-confirm',true):'');
  const limit=panel('이용 한도',row('하루 가상 한도',won(c.dailyLimit))+row('모의 날짜 이용 금액',won(c.todaySpent))+`<progress class="card-usage" max="${c.dailyLimit}" value="${c.todaySpent}" aria-label="모의 날짜 카드 한도 사용"></progress>`+row('남은 한도',won(c.todayRemaining))+`<p class="muted">${esc(c.clockDate)} 기준 · 취소하지 않은 승인 합계 · 모의 날짜가 바뀌면 하루 한도가 새로 적용됩니다.</p><form data-form="card-limit"><label>변경할 하루 한도 (원)<input name="dailyLimit" type="number" required min="1" max="10000000" step="1" value="${c.dailyLimit}"></label><button>한도 변경 미리보기</button></form>`);
  const payments=c.payments.length?c.payments.map(p=>`<div class="card-payment-entry">${row(esc(p.merchant),won(p.amount))}${row('당시 출금·취소 환급 계좌',esc(p.sourceAccount?.name||checkingName(p.sourceAccountId)))}${p.discountAmount?row('당시 즉시 할인 / 실제 출금',won(p.discountAmount)+' / '+won(p.netAmount)):''}<p>${esc(p.mockDate)}${p.cardNumberSuffix?' · 카드 끝자리 '+esc(p.cardNumberSuffix):''} · ${cardCategories[p.category]} · <strong>${esc(p.status)}</strong></p>${p.status==='승인 완료'?btn('결제 취소 미리보기','card-cancel-preview:'+p.id)+disputeForm(p):`<small>취소 반영 ${date(p.cancelledAt)}</small>`}</div>`).join(''):'<div class="empty-state">'+icon('card')+'<p>가상 카드 이용 내역이 없습니다.</p><span>아래 결제 체험에서 승인과 취소를 확인할 수 있어요.</span></div>';
  const simulation=`<details class="card-demo"><summary>가상 결제 체험</summary><p class="muted">입출금계좌의 가상 잔액과 카드 한도에 반영됩니다.</p><form data-form="card-payment"><label>결제 유형<select name="channel"><option value="store">매장</option><option value="online">온라인</option><option value="overseas">해외</option></select></label><label>가상 가맹점<input name="merchant" required maxlength="40" placeholder="온결 카페"></label><label>결제할 금액 (원)<input name="amount" type="number" required min="1" max="100000000" step="1"></label><label>분류<select name="category">${Object.entries(cardCategories).map(([value,label])=>`<option value="${value}">${label}</option>`).join('')}</select></label><button>가상 결제 미리보기</button></form></details>`;
  return heading('카드')+extraCardsPanel(c.extraCards||[])+cardControlsPanel(c.controls)+retailApproval('card-dispute-confirm')+panel('나의 카드 혜택',row('이용 상품',esc(c.benefits.product.name))+row('카드 출금 계좌',esc(c.sourceAccount.name)+' · '+esc(c.sourceAccount.number))+btn('출금 계좌 연결 관리','page:출금 계좌 연결')+row('이번 모의 달 할인 합계',won(c.benefits.totalDiscount))+row('현재 상품 남은 월 할인 한도',won(c.benefits.productDiscountRemaining))+`<p class="form-help">${esc(c.benefits.month)} 기준 · 취소 제외 · 결제 즉시 할인 · 과거 조건 보존</p>`+btn('체크카드 상품 비교','page:카드 상품'))+`<div class="card-workspace">${bankCard()}<div>${panel('온결 체크',controls)}</div></div>`+cardOperationPreview()+`<div class="business-grid">${limit}${panel('카드 이용 내역',payments+(c.olderPaymentsOmitted?'<p class="muted">최근 100건을 표시합니다.</p>':'')+simulation)}</div>`+panel('카드 변경 기록',c.history.length?`<details><summary>최근 처리 ${c.history.length}건</summary>${c.history.map(e=>row(esc(e.action),date(e.at))).join('')}${c.olderHistoryOmitted?'<p>최근 50건을 표시합니다.</p>':''}</details>`:'<p class="muted">아직 변경한 기록이 없습니다.</p>');
}
function cardOperationPreview(){
  const p=pending;if(!p||!['card-limit','card-payment','card-cancel','card-lost','card-replacement'].includes(p.type))return '';
  const config={
    'card-limit':['한도 변경 확인',row('현재 한도',won(p.previousLimit))+row('변경할 한도',won(p.dailyLimit)),'카드 한도 변경 확정'],
    'card-payment':['가상 결제 확인',row('가맹점',esc(p.merchant))+row('결제 금액',won(p.amount))+row('즉시 할인',won(p.discountAmount||0))+row('실제 출금',won(p.netAmount??p.amount))+row('결제 후 잔액',won(p.balance-(p.netAmount??p.amount)))+row('결제 후 남은 한도',won(p.remainingLimit)),'가상 결제 확정'],
    'card-cancel':['가상 결제 취소 확인',row('가맹점',esc(p.merchant))+row('원 결제 금액',won(p.amount))+row('복구할 실제 출금액',won(p.netAmount??p.amount))+row('취소 후 잔액',won(p.balance+(p.netAmount??p.amount))),'가상 결제 취소 확정'],
    'card-lost':['카드 분실 신고 확인','<p>가상 카드가 잠기고 결제가 차단됩니다. 재발급 후 새 카드의 잠금을 해제해야 합니다.</p>','카드 분실 신고 확정'],
    'card-replacement':['가상 카드 재발급 신청 확인','<p>분실 카드의 가상 재발급을 신청합니다. 관리자 시연 처리 후 발급 상태가 갱신됩니다.</p>','재발급 신청 확정']
  }[p.type];
  return panel(config[0],(p.sourceAccount?row(p.type==='card-cancel'?'환급 계좌':'출금 계좌',esc(p.sourceAccount.name)+' · '+esc(p.sourceAccount.number)):'')+config[1]+btn(config[2],p.type+'-confirm',true));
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
  return heading('나의 금융')+everydayNavigation()+portfolioSummary()+`<div class="dashboard-top"><section class="asset-hero"><div class="asset-top"><span class="account-label">${icon('account')} <span class="account-name">${esc(state.preferences.accountAlias)}</span> <span>KRW</span></span><span class="asset-date">${esc(today)}</span></div><p class="balance-label">연결 계좌의 가상 원화 잔액</p><strong class="balance">${won(state.balance)}</strong><div class="asset-actions">${btn('가상 이체','page:이체',true)}${btn('계좌 상세','page:계좌')}</div><div class="asset-foot"><span>${icon('shield')} 확인 후 확정하는 가상 이체</span><span>대표 입출금계좌</span></div></section><section class="card-summary"><div class="section-heading"><h2>나의 카드</h2>${btn('카드 관리','page:카드')}</div>${bankCard()}</section></div>`+
    `<div class="quick-services">${quick('account','계좌 조회','잔액과 거래 내역','page:계좌')}${quick('calendar','이체 예약','예약과 반복 이체 관리','transfer-tab:schedule')}${quick('document','서류 발급','증명서와 확인증','page:계좌')}${quick('chat','고객 문의','접수와 답변 확인','page:고객 문의')}</div>`+
    `<div class="dashboard-metrics"><div><span>이번 달 이체</span><strong>${won(total)}</strong><small>${monthly.length}건의 가상 이체</small></div><div><span>이체 예약</span><strong>${upcoming.length}<em>건</em></strong><small>모의 ${state.day}일차 기준</small></div><div><span>나의 문의</span><strong>${state.tickets.length}<em>건</em></strong><small>답변 ${state.tickets.filter(t=>t.status==='답변 완료').length}건</small></div></div>`+
    favoriteStrip()+`<section class="product-gateway"><div><span>온결 금융상품</span><h2>목표에 맞는 예금과 적금을 찾아보세요</h2><p>12종 상품의 상세 조건·금리·예상 이자를 비교할 수 있어요.</p></div>${btn('금융상품몰','page:상품몰',true)}</section>`+(state.savings.activePrincipal?panel('나의 예·적금 자산',row('연결 계좌와 예·적금 원금 합계',won(state.savings.totalAssets))+row('운용 중인 예금 원금',won(state.savings.termPrincipal))+row('운용 중인 적금 원금',won(state.savings.installmentPrincipal))+btn('예금 계좌 확인','page:예금 상품')):`<section class="product-teaser"><div><span>가상 예금</span><h2>기간과 금리를 비교해 보세요</h2><p>모의 가입부터 만기 지급까지 체험할 수 있어요.</p></div>${btn('상품 비교','page:예금 상품')}</section>`)+`<div class="dashboard-bottom"><section><div class="section-heading"><h2>최근 거래</h2>${btn('전체 거래','page:계좌')}</div>${transactions()}</section><section><div class="section-heading"><h2>예정 업무</h2>${btn('예약 관리','transfer-tab:schedule')}</div>${upcoming.length?upcoming.slice(0,3).map(s=>row(esc(s.recipient)+' · '+(s.nextDate?esc(s.nextDate)+' 반복':'모의 '+s.day+'일차'),won(s.amount))).join(''):`<div class="upcoming-empty">${icon('calendar')}<strong>예약된 이체가 없습니다.</strong><p>미리 등록한 이체를 모의 시계로 관리할 수 있어요.</p></div>`}<div class="notice-preview">${icon('bell')}<div><strong>최근 알림</strong><p>${esc(state.notices[0]||'새로운 알림이 없습니다.')}</p></div></div></section></div>`;
}
function businessNavigation(){
  return `<div class="transfer-tabs business-tabs" aria-label="기업 업무 메뉴">${[['홈','입금 대조'],['내 업무','내 업무·양식'],['기록 등록','청구서·입금 등록']].map(([id,label])=>`<button type="button" data-action="page:${id}" aria-pressed="${page===id}">${label}</button>`).join('')}</div>`;
}
function businessRecordsPage(){
  const preview=pending&&['invoice','deposit'].includes(pending.type)?panel('등록 내용을 확인해 주세요',row('등록 종류',pending.type==='invoice'?'가상 청구서':'가상 입금')+row('대상',esc(pending.customer||pending.payer))+row('금액',won(pending.amount))+row('청구서 번호',esc(pending.invoiceId||pending.invoice||'번호 없음'))+row(pending.type==='invoice'?'입금 예정일':'입금일',esc(pending.due||pending.receivedDate))+remittanceAllocation(pending)+`<p class="muted">합성 업무 기록입니다. 실제 계좌 입출금은 발생하지 않습니다.</p>`+btn('등록 확정',pending.type+'-confirm',true)):'';
  return heading('기업 기록 등록')+`<p class="muted">청구서와 입금을 각각 등록한 뒤 입금 대조에서 확인합니다. 청구서 번호가 없는 입금도 기록할 수 있습니다.</p>`+preview+`<div class="business-grid">`+panel('청구서 등록',`<form data-form="invoice"><label>청구서 번호<input name="invoiceId" required maxlength="40" pattern="INV-[A-Z0-9][A-Z0-9\\-]{0,35}" placeholder="INV-205"></label><label>거래처<input name="customer" required maxlength="40"></label><label>청구 금액 (원)<input name="amount" required type="number" min="1" max="100000000" step="1"></label><label>입금 예정일<input name="due" type="date" required value="${esc(state.businessDate)}"></label><button class="primary">청구서 등록 미리보기</button></form>`)+panel('입금 등록',`<form data-form="deposit"><label>입금자<input name="payer" required maxlength="40"></label><label>입금 금액 (원)<input name="amount" required type="number" min="1" max="100000000" step="1"></label><label>입금의 청구서 번호 (선택)<input name="invoice" maxlength="100" placeholder="번호가 없으면 비워두세요" list="business-invoices"></label><label>입금일<input name="receivedDate" type="date" required max="${esc(state.businessDate)}" value="${esc(state.businessDate)}"></label><label>가상 송금 안내 (선택)<textarea name="remittanceAdvice" maxlength="1200" aria-label="가상 송금 안내 (선택)" placeholder="예: INV-205에 100,000원과 INV-206에 50,000원을 배분해 주세요."></textarea></label><details><summary>로컬 메일 파일에서 원문 가져오기</summary><label>송금 안내 EML 파일<input type="file" name="adviceMail" accept=".eml,message/rfc822"></label><button type="button" data-advice-mail>메일 본문 가져오기</button></details><details><summary>원문의 배분 항목 직접 입력</summary><button type="button" data-advice-candidates>원문에서 배분 후보 찾기</button><p data-advice-status role="status"></p><label>검토한 배분 항목<textarea name="reviewedAdviceLines" maxlength="1200" placeholder="INV-205: 100,000원&#10;INV-206: 50,000원"></textarea></label></details><button class="primary">입금 등록 미리보기</button></form><datalist id="business-invoices">${state.invoices.map(i=>`<option value="${esc(i.id)}">${esc(i.customer)}</option>`).join('')}</datalist>`)+`</div>`;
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
    <h2>청구서별 배분</h2>${entries.map(item=>row(esc(item.invoiceId)+' · '+(item.reversedBy?'정정됨':'확정 유지'),
      won(item.total)+' '+btn('청구서 보고서 보기','page:'+item.id)+(item.reversedBy?' '+btn('정정 보고서 보기','page:'+item.reversedBy):''))).join('')}
    ${remittanceSource(first.adviceBasis?.text,first.adviceBasis?.reviewedAdviceLines,first.adviceBasis?.adviceReview)}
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
      ${row('확정 후 미수금',won(report.remaining))}${row('입금 예정일',esc(report.due))}${reconciliationBasis(report.ruleBasis)}${report.overrideReason?row('수동 대조 사유',esc(report.overrideReason)):''}
      ${report.reversedBy?`<div class="approval-card"><strong>정정된 확정 기록</strong><p>위 합계는 원본 발급 당시 값입니다. 이후 정정 보고서에서 미수금 변경을 확인하세요.</p>${btn('정정 보고서 보기','page:'+report.reversedBy)}</div>`:''}
      <h2>포함 입금</h2>${list(report.included)}${!report.batchId&&report.carryover?.length?`<h2>확정 당시 이월 잔액</h2>${list(report.carryover)}`:''}<h2>제외 입금</h2>${list(report.excluded)}
      ${remittanceSource(report.adviceBasis?.text,report.adviceBasis?.reviewedAdviceLines,report.adviceBasis?.adviceReview)}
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
  return targets+remittanceSource(preview.remittanceAdvice,preview.reviewedAdviceLines,preview.adviceReview);
}

function adviceEvidenceRows(items){
  const methods={'explicit-pair':'같은 줄의 번호·원화 금액','labelled-amount':'명시된 배분액','labelled-block':'줄이 나뉜 배분액','allocation-column':'표의 배분액 열'};
  return items.map(item=>`<article class="advice-proof-item">${row(esc(item.invoiceId),won(item.amount))}<p class="advice-proof-caption">${esc(methods[item.method]||'원문 대조')} · ${item.source.lineStart===item.source.lineEnd?esc(item.source.lineStart)+'행':esc(item.source.lineStart)+'–'+esc(item.source.lineEnd)+'행'}</p><blockquote>${esc(item.source.quote)}</blockquote>${item.headerSource?`<details><summary>표 머리글 확인</summary><blockquote>${esc(item.headerSource.quote)}</blockquote></details>`:''}</article>`).join('');
}

function adviceWarning(item){
  const message=esc(item.message);
  if(!item.source)return `<p class="advice-proof-warning">${message}</p>`;
  return `<details class="advice-proof-warning"><summary>${esc(item.source.lineStart)}행 · ${message}</summary><blockquote>${esc(item.source.quote)}</blockquote></details>`;
}
function adviceTableTotals(totals=[]){
  return totals.map(({amount,source})=>`<details><summary>원문 표 합계 ${won(amount)} · ${esc(source.lineStart)}행</summary><blockquote>${esc(source.quote)}</blockquote></details>`).join('');
}
function remittanceSource(text,reviewedLines,proof){
  return text?`<details><summary>가상 송금 안내 원문</summary><p>${esc(text).replace(/\r?\n/g,'<br>')}</p>${reviewedLines?`<p><strong>검토한 배분 항목</strong><br>${esc(reviewedLines).replace(/\r?\n/g,'<br>')}</p>`:''}${proof?`<div class="advice-proof"><h3>원문에서 확인한 배분 근거</h3>${adviceTableTotals(proof.tableTotals)}${adviceEvidenceRows(proof.selected)}${proof.notSelected?.length?`<p>검토에 포함하지 않은 원문 후보 ${proof.notSelected.length}건</p>`:''}</div>`:''}</details>`:'';
}
function batchMatchRows(proposal){
  return row('대상 입금',esc(proposal.depositId))+
    proposal.matches.map(match=>row(esc(match.invoiceId)+' · 미수금 '+won(match.remaining),won(match.total)+' 배분')).join('')+
    remittanceSource(proposal.adviceBasis?.text,proposal.adviceBasis?.reviewedAdviceLines,proposal.adviceBasis?.adviceReview)+row('전체 배분액',won(proposal.total))+row('일괄 확정 후 이월액',won(proposal.carryover))+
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
  if(admin&&page==='상품 조건 관리')return productAdminPage();
  const tickets=state.tickets.map(t=>{
    const assignment=admin && t.status==='접수'?`<form data-form="assignment" data-id="${esc(t.id)}"><label>배정 직원<select name="assignee" aria-label="배정 직원"><option value="">미배정</option>${state.staff.map(user=>`<option value="${esc(user.id)}" ${t.assignee===user.id?'selected':''}>${esc(user.name)}</option>`).join('')}</select></label><button>문의 배정 저장</button></form>`:'';
    const reviews=t.reviews?.length?`<details><summary>심사 기록</summary>${t.reviews.map(item=>`<p>${esc(item.action)} · ${esc(item.by)} · ${date(item.at)}${item.action==='배정'?' · '+esc(item.from||'미배정')+' → '+esc(item.to||'미배정'):''}${item.reason?' · '+esc(item.reason):''}</p>`).join('')}</details>`:'';
    return panel(esc(t.subject),row('문의 상태',esc(t.status))+row('담당 직원',esc(t.assignee||'미배정'))+assignment+
      (t.transfer?row('이체 '+esc(t.transfer.recipient),won(t.transfer.amount)):'')+
      disputeDetails(t)+disputeRefund(t)+attachmentsHtml(t.attachments)+voiceShareHtml(t)+ticketEvidenceHtml(t,false)+t.evidence.map(e=>`<p><strong>${esc(e.source)}</strong> · ${esc(e.detail)}</p>`).join('')+reviews+
      (t.reply?`<p>${esc(t.reply)}</p>`:`<form data-form="reply" data-id="${esc(t.id)}" data-revision="${t.attachmentRevision??0}">
      ${btn('상담 답변 초안 만들기','support-draft')}<div class="support-draft"></div>
      ${t.evidenceRequest?.status==='보완 대기'?'<p>답변을 확정하면 열려 있는 보완 요청이 종료됩니다.</p>':''}
      ${t.cardDispute?'<label>검토 결과<select name="disputeOutcome" required><option value="">결과 선택</option><option>승인 확인</option><option>결제 이상 의심</option><option>추가 확인 안내</option></select></label><p>검토 결과와 답변이 고객에게 전달됩니다. 이 절차에서 결제 금액은 변경하지 않습니다.</p>':''}
      <label>고객 채팅에 보낼 답변<textarea required maxlength="1000" name="reply"></textarea></label><button class="primary">답변 확정</button></form>`));
  }).join('');
  return heading(admin?'시연 데이터 관리':'고객 문의 검토')+(admin?panel('가상 상품 운영',btn('상품 조건 관리','page:상품 조건 관리',true)):'')+`<div class="dashboard-metrics"><div><span>${admin?'전체 접수 문의':'배정된 문의'}</span><strong>${state.tickets.length}<em>건</em></strong><small>현재 계정 조회 범위</small></div><div><span>답변 대기</span><strong>${state.tickets.filter(t=>t.status==='접수').length}<em>건</em></strong><small>근거 검토 필요</small></div><div><span>답변 완료</span><strong>${state.tickets.filter(t=>t.status==='답변 완료').length}<em>건</em></strong><small>고객에게 전달</small></div></div>`+(admin?panel('개인 고객 1 · 지연 거래',state.delayed?'<p>가상 월세 거래가 반영되었습니다.</p>':btn('지연 월세 거래 반영','delay',true))+panel('예약 이체 모의 시계',`<p>모의 ${state.day}일차 · ${esc(state.clockDate)}</p><form data-form="clock"><label>진행할 일수<input name="days" type="number" required min="1" max="365" value="1"></label><button>모의 시계 진행</button></form>`):'')+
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
  renderChat();
}
function renderChat() {
  const previous=chat.querySelector('form[data-form="chat"] input[name="text"]');
  const focused=previous===document.activeElement;
  const selection=focused?[previous.selectionStart,previous.selectionEnd,previous.selectionDirection]:undefined;
  const prompts={personal:'지난달 월세 찾아줘',business:'미처리 중 10만 원 이상',staff:'접수 문의',admin:'지연 거래 상태'};
  const aiPrompts={personal:'홍길동에게 5만 원 보내줘',business:'D-101 D-102 정산 미리보기',staff:'배정된 접수 문의 보여줘',admin:'접수 문의 보여줘'};
  const welcome=`<div class="chat-welcome"><span class="assistant-symbol">${icon('chat')}</span><h3>어떤 업무를 도와드릴까요?</h3><p>계좌 조회와 약관 확인부터<br>가상 이체의 확인까지 도와드려요.</p><div class="prompt-list">${chatSuggestions().map(([label],index)=>btn(label,'prompt:'+index)).join('')}</div></div>`;
  chat.innerHTML=chatOpen?`<div class="panel chat-panel"><div class="chat-heading"><span class="assistant-symbol">${icon('chat')}</span><div><h2 id="chat-title">온결 AI</h2><p>${aiMode==='local'?'내 PC에서 처리하는 금융 도우미':'가상 업무를 돕는 금융 도우미'}</p></div><button class="close-chat" data-action="chat-close" aria-label="채팅 닫기">${icon('close')}</button></div><details class="chat-settings"><summary>응답 방식 · ${aiMode==='local'?'로컬 AI':'규칙 기반'}</summary><label>응답 방식<select id="ai-mode" aria-label="응답 방식"><option value="rules" ${aiMode==='rules'?'selected':''}>규칙 기반</option><option value="local" ${aiMode==='local'?'selected':''}>로컬 AI</option></select></label><small>${esc(aiStatus?.reason)}${aiStatus?.ready?' · '+esc(aiStatus.chatModel):''}</small></details>${selected?`<p class="selected-context">선택 거래 · ${esc(state.transfers?.find(t=>t.id===selected)?.recipient)}</p>`:''}<div class="messages" aria-live="polite">${state.messages.length?messages():welcome}</div><div class="chat-tasks">${aiWorkflows()}${chatTransfer()}${chatRemittance()}${pending?.type==='inquire'?`<form data-form="ticket"><p>공유 거래 ${esc(pending.id)}</p><label>문의 내용<input name="subject" required></label><button class="primary">이 거래로 문의 접수</button></form>`:''}</div><form data-form="chat" class="chat-composer"><label>메시지<input required name="text" placeholder="${aiMode==='local'?aiPrompts[role]:prompts[role]}"></label><button class="primary">보내기</button></form><div class="chat-footer"><span>가상 은행 · 시연용</span>${btn('AI 평가','page:AI 평가')}</div></div>`:'';
  const composer=chat.querySelector('form[data-form="chat"] input[name="text"]');
  if(composer){
    composer.value=chatDraft;
    if(focused){composer.focus({preventScroll:true});composer.setSelectionRange(...selection);}
  }
  syncChatLayout();
  const log=chat.querySelector('.messages');
  if (log) log.scrollTop=log.scrollHeight;
}
function syncChatLayout() {
  const modal=mobileView.matches&&chatOpen;
  const toggle=nav.querySelector('[data-action="chat-toggle"]');
  if(toggle){toggle.classList.toggle('is-open',chatOpen);toggle.setAttribute('aria-expanded',String(chatOpen));toggle.setAttribute('aria-controls','chat');}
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
  if (role==='personal') return (aiMode==='local'?[['잔액 조회','잔액 알려줘'],['이체 약관','예약 이체 실패 약관'],['확인증 발급','이체확인증 발급']]:[['잔액증명서','잔액증명서 발급'],['이체 내역','이번 달 이체 내역'],['월세 확인','지난달 월세 찾아줘']]).concat([['카드 상태','카드 상태 보여줘'],['계좌번호 확인','내 계좌번호 알려줘']]);
  if (role==='business') return [['미수금 확인','미수금'],['정산 미리보기','D-101 D-102 정산 미리보기']];
  return [['접수 문의 확인','접수 문의']];
}
// The mobile stylesheet can hide the chat (and blur its input) before this
// media-query callback runs. Remember the last explicit focus destination.
document.addEventListener('focusin',event=>{chatHasFocus=chat.contains(event.target);});
mobileView.addEventListener('change',event=>{
  // A queued resize notification may describe an already-restored viewport.
  if(mobileView.matches&&!chatHasFocus)chatOpen=false;
  if(state)syncChatLayout();
});
rolePicker.onchange=()=>run(()=>login(rolePicker.value));
document.addEventListener('change',event=>{
  if(event.target.dataset.stepKind!==undefined){const index=Number(event.target.dataset.stepKind);captureWorkDraft();workDraft.steps[index]=defaultStep(event.target.value);render();return main.querySelector(`[name="kind-${index}"]`)?.focus();}
  if(event.target.id==='alert-kind'){const data=new FormData(event.target.form);editingAlert={...editingAlert,name:data.get('name'),kind:data.get('kind'),accountId:data.get('accountId')||editingAlert?.accountId||'DEMO-CHECKING',threshold:Number(data.get('threshold')),sourceKind:'all',enabled:data.get('enabled')==='on'};render();return main.querySelector('#alert-kind')?.focus();}
  if(event.target.dataset.workReportMode!==undefined){const index=Number(event.target.dataset.workReportMode),mode=event.target.value;captureWorkDraft();workDraft.steps[index]=mode==='record'?{kind:'settlement-report',settlementId:state.settlements[0]?.id||''}:{kind:'settlement-report',sourceStep:1};render();return main.querySelector(`[name="reportMode-${index}"]`)?.focus();}
  if(event.target.dataset.workSelection!==undefined){const index=Number(event.target.dataset.workSelection);captureWorkDraft();render();return main.querySelector(`[name="selection-${index}"]`)?.focus();}
  if (event.target.id==='ai-mode') { aiMode=event.target.value;renderChat(); }
});
document.addEventListener('click', event=>{
  const trigger=event.target.closest('[data-action]');
  const action=trigger?.dataset.action;
  if (!action) return;
  const [name,id]=action.split(':');
  recordMenuVisit(action);
  if(name.startsWith('menu-'))return run(async()=>{await menuAction(name,id);});
  if(name.startsWith('product-admin-'))return run(async()=>{await productAdminAction(name,id);});
  if(name.startsWith('everyday-'))return run(async()=>{await everydayAction(name,id);});
  if (name==='retry') return run(lastRetry);
  if(name==='security-prompt'||name==='security-cancel'){revokeAllPrompt=name==='security-prompt';return render();}
  if(name==='security-session-prompt'||name==='security-session-cancel'){revokeSessionId=id;return render();}
  if (name==='logout') return run(async()=>{
    await api('logout');
    token='';
    retryKeys.clear();
    location.replace('/portfolio');
  });
  if (name==='print') return print();
  if(name==='completion-dismiss'){completionNotice=undefined;main.querySelector('.completion-notice')?.remove();return;}
  if(name==='alert-editor-close'){editingAlert=undefined;return render();}
  if(name==='alert-edit'){editingAlert={...alertData.rules.find(r=>r.id===id)};return render();}
  if(name==='page'&&id==='상품몰')return run(async()=>{productData=await api('product-catalog',productFilters);page=id;if(mobileView.matches)chatOpen=false;renderProductDestination();});
  if(name==='payee-edit'){editingPayee={...state.payees.find(p=>p.id===id)};return render();}
  if(name==='payee-edit-cancel'){editingPayee=undefined;return render();}
  if(name==='receipt-payee'&&receipt?.destinationNumber){
    const saved=state.payees.find(p=>(p.accountNumber||'').toUpperCase()===receipt.destinationNumber);
    editingPayee=saved?{...saved}:{bankName:'온결은행',accountNumber:receipt.destinationNumber};
    page='이체';transferTab='payees';pending=undefined;chatOpen=false;
    renderProductDestination();
    return main.querySelector('form[data-form="payee"] input[name="name"]')?.focus();
  }
  if(name==='account-copy')return run(async()=>{await navigator.clipboard.writeText(state.accountOverview.demoAccountNumber);completionNotice={page,title:'시연 계좌번호를 복사했습니다',detail:'실제 은행 계좌번호가 아닌 OG-DEMO 시연 번호입니다.'};render();});
  if(name==='transfer-again'){
    const t=state.transfers.find(t=>t.id===id)||(receipt?.id===id?receipt:null);
    if(!t)return;
    pending=undefined;page='이체';transferTab='instant';if(mobileView.matches)chatOpen=false;
    if(t.destinationNumber){
      internalTransferDraft={accountNumber:t.destinationNumber,amount:t.amount,sourceAccountId:t.sourceAccountId,memo:t.memo||''};
      renderProductDestination();return main.querySelector('form[data-form="everyday-internal-transfer"] input[name="accountNumber"]')?.focus();
    }
    selectedPayee=t.recipient;selectedPayeeId=state.payees.some(p=>p.id===t.payeeSnapshot?.id)?t.payeeSnapshot.id:'';
    transferDraft={amount:t.amount,sourceAccountId:t.sourceAccountId,memo:t.memo||'',senderName:t.senderName||''};
    return renderProductDestination();
  }
  if(name==='page'&&id==='카드 상품'||name==='card-product-view')return run(async()=>{cardProductsData=await api('card-products');page='카드 상품';if(mobileView.matches)chatOpen=false;renderProductDestination();if(name==='card-product-view')main.querySelector(`[data-card-product-id="${CSS.escape(id)}"]`)?.scrollIntoView({block:'start'});});
  if(name==='product-reset')return run(async()=>{productFilters={};productData=await api('product-catalog');render();});
  if(name==='product-select'){
    if(productCompareIds.includes(id))productCompareIds=productCompareIds.filter(i=>i!==id);
    else if(productCompareIds.length<3)productCompareIds.push(id);
    else {notice.textContent='상품은 세 개까지 비교할 수 있습니다.';notice.hidden=false;return;}
    return render();
  }
  if(name==='product-clear'){productCompareIds=[];return render();}
  if(name==='product-detail')return run(async()=>{productDetail=await api('product-detail',{productId:id});productCalculation=undefined;productDraft={};page='상품 상세';if(mobileView.matches)chatOpen=false;renderProductDestination();});
  if(name==='schedule-detail')return run(async()=>{scheduleDetail=await api('schedule-detail',{id});pending=undefined;page='예약 이체 상세';if(mobileView.matches)chatOpen=false;renderProductDestination();});
  if(name==='savings-detail')return run(async()=>{savingsDetail=await api('savings-account-detail',{id});pending=undefined;page='예·적금 계약 상세';if(mobileView.matches)chatOpen=false;renderProductDestination();});
  if(name==='product-favorite')return run(async()=>{const saved=(productData?.favorites||state.preferences.productFavorites||[]).includes(id);await api('product-favorite',{productId:id,saved:!saved});productData=await api('product-catalog',productFilters);state=await api('state');render();});
  if(name==='product-compare')return run(async()=>{if(productCompareIds.length<2)throw new Error('비교할 상품을 두 개 이상 담아 주세요.');productComparison=await api('product-compare',{productIds:productCompareIds});page='상품 비교';if(mobileView.matches)chatOpen=false;renderProductDestination();});
  if(name==='product-chat'){
    chatOpen=true;renderChat();
    const input=chat.querySelector('input[name="text"]');input.value=productDetail.product.name+'의 금리와 우대조건 알려줘';return input.form.requestSubmit();
  }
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
  if (name==='page')return run(async()=>{page=id;billFocusId=undefined;if(mobileView.matches)chatOpen=false;await refresh();window.scrollTo({top:0,left:0,behavior:'instant'});});
  if(name==='payee-use'){
    const p=state.payees.find(p=>p.id===id);
    page='이체';transferTab='instant';pending=undefined;if(mobileView.matches)chatOpen=false;
    const accountNumber=(p.accountNumber||'').toUpperCase();
    if(/^OG-DEMO-[A-Z0-9-]{4,30}$/.test(accountNumber)){
      internalTransferDraft={accountNumber,payeeId:p.id,memo:p.memo||''};
      renderProductDestination();
      return main.querySelector('form[data-form="everyday-internal-transfer"] input[name="amount"]')?.focus();
    }
    selectedPayee=p.name;selectedPayeeId=p.id;transferDraft={memo:p.memo||''};
    return renderProductDestination();
  }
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
    renderChat();
    chat.querySelector('input[name="text"]')?.focus();
    return;
  }
  if (name==='chat-close') {
    chatOpen=false;
    renderChat();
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
    if(name==='alert-toggle'||name==='alert-delete'){const r=alertData.rules.find(r=>r.id===id);await api(name==='alert-delete'?name:'alert-update',name==='alert-delete'?{id,revision:r.revision}:{...Object.fromEntries(['id','revision','name','kind','threshold','sourceKind','accountId'].map(k=>[k,r[k]])),enabled:!r.enabled});editingAlert=undefined;return refresh();}
    if(name==='transaction-edit'){transactionDetail=await api('transaction-details',{id:decodeURIComponent(id)});page='거래 표시 관리';return render();}
    if(name==='incoming-receipt'){
      const result=await api('transaction-details',{id:decodeURIComponent(id)});
      if(result.kind!=='internal-transfer'||result.direction!=='credit')throw new Error('내부 이체 입금 거래를 선택해 주세요.');
      incomingReceipt=result;page='입금 확인증';chatOpen=false;return renderProductDestination();
    }
    if(name==='calendar-month'||name==='calendar-open'){
      calendarDay=undefined;await loadFinancialCalendar(id);
      if(name==='calendar-open'){page='예정 거래 달력';if(mobileView.matches)chatOpen=false;}
      return renderProductDestination();
    }
    if(name==='calendar-refresh'){await refresh();return;}
    if(name==='calendar-day'){if(!financialCalendar.days.some(d=>d.date===id&&!d.isPast))return;calendarDay=id;calendarVisibleCount=20;render();document.querySelector('#calendar-day-title')?.focus();return;}
    if(name==='calendar-more'){const first=calendarVisibleCount;calendarVisibleCount+=20;render();document.getElementById('calendar-entry-'+first)?.focus();return;}
    if(name==='finance-refresh'){financialData=await api('financial-summary',financialFilters);return render();}
    if(name==='security-sessions'){securitySessions=(await api(name)).sessions;return render();}
    if(name==='security-revoke-session'){
      if(id!==revokeSessionId)return;
      await api(name,{id});revokeSessionId=undefined;securitySessions=(await api('security-sessions')).sessions;return render();
    }
    if(name==='security-revoke-all'){if(!revokeAllPrompt)return;await api(name);token='';retryKeys.clear();location.replace('/portfolio');return;}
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
    if(name==='card-product-preview'||name==='card-issue-preview'){pending={type:name.slice(0,-8),...await api(name,{productId:id})};return render();}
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
      'card-cancel-confirm':()=>({title:'가상 카드 결제를 취소했습니다',detail:`${actionResult.merchant} · ${won(actionResult.netAmount??actionResult.amount)} 실제 출금액 복구`}),
      'transfer-limit-confirm':()=>({title:'가상 즉시 이체 한도를 변경했습니다',detail:'1회 '+won(actionResult.limits.perTransfer)+' / 하루 '+won(actionResult.limits.daily)}),
      'card-product-confirm':()=>({title:'가상 카드 상품을 변경했습니다',detail:actionResult.product.name+' · 과거 거래 조건 유지'}),
      'card-issue-confirm':()=>({title:'가상 체크카드를 발급했습니다',detail:actionResult.product.name,label:'나의 카드 보기',action:'page:카드'}),
      'savings-open-confirm':()=>({title:'가상 예금 가입을 완료했습니다',detail:`${actionResult.contract.name} · 원금 ${won(actionResult.principal)} · 모의 만기 ${actionResult.maturityDate}`}),
      'savings-close-confirm':()=>({title:'가상 예금 지급을 완료했습니다',detail:`${actionResult.contract.name} · ${won(actionResult.payout.payout)} 입출금계좌로 지급`}),
      'match-confirm':()=>({title:'정산 확정 기록을 저장했습니다',detail:`${actionResult.invoiceId||'기업 정산'} · ${won(actionResult.total)} · 남은 미수금 ${won(actionResult.remaining)}`,...(actionResult.settlementId?{label:'방금 정산 보고서',action:'page:'+actionResult.settlementId}:{})}),
      'policy-publish-confirm':()=>actionResult.scheduled?{title:'공개 가상 문서 개정을 예약했습니다',detail:`${actionResult.documentId} · ${actionResult.effective} 적용`}:{title:'공개 가상 문서를 개정했습니다',detail:`${actionResult.documentId} · 정정 안내 ${actionResult.corrected}건`},
      'batch-match-confirm':()=>({title:'청구서 일괄 정산을 완료했습니다',detail:`${actionResult.settlements.length}건 · 합계 ${won(actionResult.total)} · 이월 ${won(actionResult.carryover)}`,label:'일괄 정산 보고서 보기',action:'page:'+actionResult.batchId})
    }[name];
    if(completed)completionNotice={...completed(),page};
    if(name==='settlement-correction-confirm')page=actionResult.id;
    if(name==='transfer-confirm'){selectedPayee='';selectedPayeeId='';transferDraft={};}
    if(name==='rule-approve'||name==='rule-disable-confirm')rule=undefined;
    if(name.startsWith('recurring')) {editingPlan=planHistory=undefined;}
    pending=undefined;
    await refresh();
  });
});
document.addEventListener('keydown',event=>{
  if (!mobileView.matches || !chatOpen) return;
  if (event.key==='Escape') {event.preventDefault();chatOpen=false;renderChat();nav.querySelector('[data-action="chat-toggle"]')?.focus();}
  if (event.key==='Tab') {
    const focusable=[...chat.querySelectorAll('button,input,select,textarea,summary')].filter(element=>!element.disabled && element.getClientRects().length);
    const first=focusable[0],last=focusable.at(-1);
    if (event.shiftKey && document.activeElement===first) {event.preventDefault();last?.focus();}
    else if (!event.shiftKey && document.activeElement===last) {event.preventDefault();first?.focus();}
  }
});
let printedDetails;
window.addEventListener('beforeprint',()=>{
  if(printedDetails)return;
  printedDetails=new Map([...document.querySelectorAll('.receipt details')].map(item=>[item,item.open]));
  for(const item of printedDetails.keys())item.open=true;
});
window.addEventListener('afterprint',()=>{
  if(!printedDetails)return;
  for(const [item,open] of printedDetails)if(item.isConnected)item.open=open;
  printedDetails=undefined;
});
document.addEventListener('input',event=>{
  const source=event.target;
  if(source.matches('form[data-form="chat"] input[name="text"]')){chatDraft=source.value;return;}
  if(source.matches('form[data-form="deposit"] textarea[name="reviewedAdviceLines"]')){
    delete source.form.dataset.adviceSourceSha256;
    delete source.dataset.suggested;
    source.form.querySelector('[data-advice-status]').textContent='수정한 항목은 직접 검토한 배분으로 저장합니다. 원문과 다시 대조해 주세요.';
    return;
  }
  if(!source.matches('form[data-form="deposit"] textarea[name="remittanceAdvice"]'))return;
  const reviewed=source.form.elements.reviewedAdviceLines;
  const status=source.form.querySelector('[data-advice-status]');
  if(reviewed.dataset.suggested===reviewed.value)reviewed.value='';
  delete reviewed.dataset.suggested;
  delete source.form.dataset.adviceSourceSha256;
  source.form.querySelector('[data-advice-proof]')?.remove();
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
      const analysis=await api('advice-analyze',{text});
      if(!form.isConnected||source.value!==text||reviewed.value!==previous)return;
      delete form.dataset.adviceSourceSha256;
      form.querySelector('[data-advice-proof]')?.remove();
      const proof=document.createElement('div');proof.dataset.adviceProof='';proof.className='advice-proof';
      proof.setAttribute('aria-label','배분 후보의 원문 근거');
      proof.innerHTML=`<h3>원문 대조 결과</h3><p class="muted">규칙 기반으로 명시된 항목만 찾습니다. 입금 등록과 정산은 미리보기에서 따로 확인합니다.</p>${analysis.warnings.map(adviceWarning).join('')}${adviceTableTotals(analysis.tableTotals)}<div class="advice-proof-list">${adviceEvidenceRows(analysis.suggestions)}</div>`;
      status.after(proof);
      if(!analysis.canApply){
        status.textContent=analysis.suggestions.length
          ?'일부 항목을 찾았습니다. 표시된 원문을 검토하고 청구서 번호와 금액을 직접 입력해 주세요.'
          :'배분 후보를 찾지 못했습니다. 원문을 확인하고 청구서 번호와 금액을 직접 입력해 주세요.';
        return;
      }
      reviewed.value=analysis.suggestions.map(item=>item.invoiceId+'='+item.amount).join('\n');
      reviewed.dataset.suggested=reviewed.value;
      form.dataset.adviceSourceSha256=analysis.sourceSHA256;
      status.textContent='배분 후보를 입력했습니다. 원문과 대조한 뒤 필요한 항목을 수정해 주세요.';
      reviewed.focus();
    });
  }
});
document.addEventListener('input',event=>{
  const form=event.target.closest('form');
  if(form?.dataset.form==='transfer'){
    const field=event.target.name;
    if(field==='recipient'){selectedPayee=event.target.value;if(!state.payees.some(p=>p.id===selectedPayeeId&&p.name===selectedPayee)){selectedPayeeId='';main.querySelector('[data-selected-payee]')?.remove();}}
    else if(['amount','memo','senderName'].includes(field))transferDraft={...transferDraft,[field]:event.target.value};
  }
  if(['product-calculate','product-join'].includes(form?.dataset.form)){
    const name=event.target.name;
    if(name==='amount'||name==='earlyDays'){
      productDraft={...productDraft,[name]:event.target.value};
      productCalculation=undefined;
      main.querySelector('.product-estimate')?.remove();
      const consent=main.querySelector('form[data-form="product-join"] [name="terms"]');
      if(consent)consent.checked=false;
    }
  }
});
document.addEventListener('submit',event=>{
  const form=event.target;
  if (!form.dataset.form) return;
  event.preventDefault();
  const data=new FormData(form);
  const requestId=crypto.randomUUID();
  if(form.dataset.form.startsWith('product-admin-'))return run(async()=>{await productAdminForm(form,data);});
  if(form.dataset.form.startsWith('everyday-'))return run(async()=>{await everydayForm(form,data);});
  run(async()=>{
    switch(form.dataset.form) {
      case 'account-alias':await api('preferences-update',{accountAlias:data.get('accountAlias'),notifications:state.preferences.notifications});break;
      case 'transfer-limits':pending={type:'transfer-limit',...await api('transfer-limit-preview',{perTransfer:Number(data.get('perTransfer')),daily:Number(data.get('daily'))})};break;
      case 'card-benefit':cardBenefitQuote=await api('card-benefit-quote',{productId:form.dataset.product,amount:Number(data.get('amount')),category:data.get('category')});return render();
      case 'savings-nickname':savingsDetail=await api('savings-nickname-update',{id:savingsDetail.account.id,revision:savingsDetail.account.revision,nickname:data.get('nickname')});break;
      case 'product-search':{
        productFilters={query:data.get('query'),kind:data.get('kind'),months:data.get('months')?Number(data.get('months')):null,goal:data.get('goal')||null,amount:data.get('amount')?Number(data.get('amount')):null,sort:data.get('sort'),benefit:data.get('benefit')||'all',favoritesOnly:data.has('favoritesOnly')};
        productData=await api('product-catalog',productFilters);return render();
      }
      case 'product-calculate':{
        productDraft={amount:Number(data.get('amount')),sourceAccountId:data.get('sourceAccountId'),earlyDays:data.get('earlyDays')===''?null:Number(data.get('earlyDays'))};
        productCalculation=await api('product-calculate',{productId:productDetail.product.id,...productDraft});return render();
      }
      case 'product-join':{
        if(!data.has('terms'))throw new Error('상품 설명과 납입 조건을 확인해 주세요.');
        productDraft={...productDraft,amount:Number(data.get('amount')),sourceAccountId:data.get('sourceAccountId'),termsAcknowledged:data.has('terms')};
        pending={type:'savings-open',...await api('savings-open-preview',{productId:productDetail.product.id,amount:productDraft.amount,sourceAccountId:productDraft.sourceAccountId})};
        render();main.querySelector('.product-detail-columns + section')?.scrollIntoView({block:'center',behavior:'smooth'});return;
      }
      case 'product-compare-calculate':productComparison=await api('product-compare',{productIds:productComparison.products.map(p=>p.id),amount:Number(data.get('amount'))});return render();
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
      case 'alert':{const values={name:data.get('name'),accountId:data.get('accountId'),kind:data.get('kind'),threshold:Number(data.get('threshold')),sourceKind:data.get('sourceKind')||'all',enabled:data.get('enabled')==='on'};if(editingAlert?.id){values.id=editingAlert.id;values.revision=editingAlert.revision;}await api(editingAlert?.id?'alert-update':'alert-create',values);editingAlert=undefined;break;}
      case 'transaction-annotation':await api('transaction-annotate',{id:transactionDetail.id,revision:transactionDetail.annotationRevision,alias:data.get('alias'),category:data.get('category')||null});transactionDetail=await api('transaction-details',{id:transactionDetail.id});break;
      case 'savings-open':pending={type:'savings-open',...await api('savings-open-preview',{productId:form.dataset.product,amount:Number(data.get('amount')),sourceAccountId:data.get('sourceAccountId')})};break;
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
      case 'deposit':pending={type:'deposit',...await api('deposit-preview',{payer:data.get('payer'),amount:Number(data.get('amount')),invoice:data.get('invoice'),receivedDate:data.get('receivedDate'),remittanceAdvice:data.get('remittanceAdvice'),reviewedAdviceLines:data.get('reviewedAdviceLines'),adviceSourceSHA256:form.dataset.adviceSourceSha256||''})};break;
      case 'financial-summary':financialFilters={period:data.get('period'),horizon:Number(data.get('horizon'))};financialData=await api('financial-summary',financialFilters);return render();
      case 'preferences':await api('preferences-update',{accountAlias:data.get('accountAlias'),notifications:data.get('notifications')==='on'});break;
      case 'payee':{const fields={name:data.get('name'),alias:data.get('alias'),bankName:data.get('bankName')||'',accountNumber:data.get('accountNumber')||'',memo:data.get('memo')||''};if(editingPayee?.id)Object.assign(fields,{id:editingPayee.id,revision:editingPayee.revision});await api(editingPayee?.id?'payee-update':'payee-create',fields);editingPayee=undefined;break;}
      case 'ledger':{
        ledgerFilters={accountId:data.get('accountId')||null,fromDate:data.get('fromDate')||null,toDate:data.get('toDate')||null,minAmount:data.get('minAmount')===''?null:Number(data.get('minAmount')),maxAmount:data.get('maxAmount')===''?null:Number(data.get('maxAmount')),name:data.get('name'),kind:data.get('kind'),direction:data.get('direction')};
        ledgerResult=await api('ledger-search',ledgerFilters);return render();
      }
      case 'card-limit':pending={type:'card-limit',...await api('card-limit-preview',{dailyLimit:Number(data.get('dailyLimit'))})};break;
      case 'card-payment':pending={type:'card-payment',...await api('card-payment-preview',{merchant:data.get('merchant'),amount:Number(data.get('amount')),category:data.get('category'),channel:data.get('channel')})};break;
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
        const input={recipient:data.get('recipient'),sourceAccountId:data.get('sourceAccountId'),amount:Number(data.get('amount')),unit:data.get('unit'),interval:Number(data.get('interval')),firstDate:data.get('firstDate'),remainingRuns:Number(data.get('remainingRuns'))};
        if(form.dataset.planId)input.planId=form.dataset.planId;
        pending={type,...await api(type+'-preview',input)};break;
      }
      case 'transfer':selectedPayee=data.get('recipient');pending={type:'transfer',...await api('transfer-preview',{recipient:selectedPayee,amount:Number(data.get('amount')),sourceAccountId:data.get('sourceAccountId'),memo:data.get('memo')||'',senderName:data.get('senderName')||'',payeeId:state.payees.some(p=>p.id===selectedPayeeId&&p.name===selectedPayee)?selectedPayeeId:null})};break;
      case 'statement':
        statement=await api('statement',{kind:'transactions',month:data.get('month')});
        page='계좌 서류';
        break;
      case 'schedule': pending={type:'schedule',...await api('schedule-preview',{recipient:data.get('recipient'),sourceAccountId:data.get('sourceAccountId'),amount:Number(data.get('amount')),days:Number(data.get('days'))})}; break;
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
        if (['chat-everyday','chat-transfer','chat-match','chat-batch-match','chat-remittance-form','chat-remittance-preview','chat-savings-open','chat-card-product','chat-transfer-limit'].includes(pending?.type)) pending=undefined;
        const text=data.get('text');
        // Programmatic suggestions submit without an input event. Clear only
        // this accepted message, preserving a newer draft typed during inference.
        if(form.isConnected&&form.elements.text.value===text)chatDraft=text;
        const reply=await api(aiMode==='local'?'ai-chat':'chat',aiMode==='local'?{text,selected,requestId,parentId:aiParent}:{text,selected});
        if(chatDraft===text)chatDraft='';
        if (aiMode==='local') aiParent=reply.id;
        if (reply.remittanceForm) pending={type:'chat-remittance-form'};
        else if (aiMode!=='local' && reply.proposal) pending={type:reply.proposalKind==='everyday'?'chat-everyday':reply.proposalKind==='transfer-limit'?'chat-transfer-limit':reply.proposalKind==='card-product'?'chat-card-product':reply.proposalKind==='savings-open'?'chat-savings-open':reply.proposal.matches?'chat-batch-match':role==='business'?'chat-match':'chat-transfer',operation:reply.proposalOperation,...reply.proposal};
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
          await api('reply',{id:form.dataset.id,reply:data.get('reply'),attachmentRevision:Number(form.dataset.revision),...(data.has('disputeOutcome')?{disputeOutcome:data.get('disputeOutcome')}:{})});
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

function isEverydayOperation(operation){return Object.keys(everydayLabels).some(key=>operation?.startsWith(key+'-'));}
function everydayLabel(operation){if(operation==='savings-open-confirm')return '상품 가입';if(operation==='transfer-confirm')return '이체';return everydayLabels[operation?.replace(/-(?:preview|confirm)$/,'')]||'가상 업무';}
function everydayNavigation(){
  return `<div class="everyday-nav" aria-label="생활 금융 메뉴">${[['입출금계좌 관리','account'],['출금 계좌 연결','transfer'],['납부','document'],['납부 기관 연결','document'],['목표저축','shield'],['만기 알림','bell']].map(([title,name])=>navButton(title,name,'page:'+title,page===title)).join('')}</div>`;
}
function portfolioSummary(){
  const p=state.portfolio;
  return `<section class="portfolio-strip" aria-label="나의 원화 자산"><div><span>원화 자산 원금 합계</span><strong>${won(p.totalAssets)}</strong></div><div><span>입출금계좌 합계</span><strong>${won(p.checkingTotal)}</strong></div><div><span>예·적금 원금</span><strong>${won(p.termPrincipal)}</strong></div><div><span>목표저축 보관액</span><strong>${won(p.goalHeld)}</strong></div></section>`;
}
function checkingName(id){return state.checking?.accounts.find(a=>a.id===(id||'DEMO-CHECKING'))?.name||'연결 계좌';}
function checkingOptions(selected,includeClosed=false){
  return state.checking.accounts.filter(a=>includeClosed||a.status==='사용 중').map(a=>`<option value="${esc(a.id)}" ${a.id===(selected||(!includeClosed&&state.checking.defaultAccountId))?'selected':''}>${esc(a.name)} · ${won(a.balance)}${a.isLinked?' · 연결 계좌':''}${a.status==='해지 완료'?' · 해지':''}</option>`).join('');
}
function mockDayAfter(days){const d=new Date(state.clockDate+'T12:00:00Z');d.setUTCDate(d.getUTCDate()+days);return d.toISOString().slice(0,10);}
async function refreshEveryday(){
  if(page==='납부 기관 연결')billConnectionsData=await api('bill-connections');
  if(page==='청구서 원본'&&billSource)billSource=await api('bill-source-read',{sourceId:billSource.sourceId});
  if(page==='출금 계좌 연결')fundingData=await api('funding-settings');
  if(page==='납부')billsData=await api('bill-list');
  if(page==='만기 알림')maturityData=await api('maturity-list');
  if(page==='입출금계좌 내역'&&checkingDetail)checkingDetail=await api('checking-detail',{id:checkingDetail.account.id});
  if(page==='목표저축 내역'&&goalDetail)goalDetail=await api('goal-detail',{id:goalDetail.goal.id});
}
function everydayRows(p,operation){
  let html='';
  if(operation==='schedule-update-confirm')return row('대상 예약',esc(p.recipient))+row('예약 번호',`<code class="bill-code">${esc(p.scheduleId)}</code>`)+row('실행일 변경',esc(p.previousSchedule.scheduledDate)+' → '+esc(p.scheduledDate))+row('금액 변경',won(p.previousSchedule.amount)+' → '+won(p.amount))+row('출금 계좌 변경',esc(p.previousSchedule.sourceAccount?.name||checkingName(p.previousSchedule.sourceAccountId))+' → '+esc(p.sourceAccount.name))+row('변경 사유',esc(p.reason))+`<p class="form-help">${esc(p.notice)}</p>`;
  if(operation==='extra-card-close-confirm')return row('해지할 추가 카드',esc(p.card.name))+row('시연 카드번호',esc(p.card.number))+row('원 출금 계좌',esc(p.sourceAccount.name))+row('해지 사유',esc(p.fields.reason))+'<p>승인 후 이 카드의 새 결제·설정 변경을 차단합니다. 다른 카드와 기존 결제·취소·환급 이력은 보존하며, 환급은 원 결제의 출금 계좌를 유지합니다.</p>';
  if(operation.startsWith('extra-card-')){
    const data=p.fields;
    return row('대상 카드',esc(data.name||p.card.name))+row('출금 계좌',esc(p.sourceAccount.name))+
      (data.amount?row('결제 금액',won(data.amount)):row('1회 카드 한도',won(data.limit))+row('상태',data.locked?'잠금':'이용 가능'));
  }
  if(operation==='internal-schedule-confirm')return row('시연 계좌번호',esc(p.accountNumber))+row('받는 분',esc(p.recipient))+row('회차별 금액',won(p.amount))+row('실행일',p.dates.map(esc).join(' · '));
  if(operation==='dispute-refund-confirm')return row('원 결제의 실제 출금액',won(p.amount));
  if(operation==='internal-protection-confirm')return row('신규 수취인 보호',p.enabled?'켜기':'끄기');
  if(operation==='internal-recipient-trust-confirm')return row('받는 분',esc(p.recipient))+row('시연 계좌번호',esc(p.accountNumber))+'<p>이 확인만으로 송금되지 않습니다.</p>';
  if(operation==='internal-transfer-confirm')return row('출금 계좌',esc(p.sourceName))+row('입금 시연 계좌번호',esc(p.accountNumber))+row('받는 분',esc(p.recipient))+row('가상 이체 금액',won(p.amount))+(p.memo?row('내 이체 메모',esc(p.memo)):'');
  if(operation==='card-controls-confirm')return row('온라인 결제',p.after.online?'허용':'차단')+row('해외 결제',p.after.overseas?'허용':'차단')+row('1회 결제 한도',won(p.before.perPayment)+' → '+won(p.after.perPayment));
  if(operation==='card-dispute-confirm')return row('가상 가맹점',esc(p.merchant))+row('결제 금액',won(p.amount))+row('접수 사유',esc(p.reason))+'<p>직원에게 접수됩니다. 결제 금액은 그대로입니다.</p>';
  if(['transfer-confirm','schedule-confirm','recurring-confirm'].includes(operation))html+=row('받는 분',esc(p.recipient))+row('가상 금액',won(p.amount))+(operation==='schedule-confirm'?row('예약 실행일','모의 '+p.day+'일차'):operation==='recurring-confirm'?row('첫 실행일',esc(p.firstDate))+row('주기·횟수',repeatLabel(p)+' · '+p.remainingRuns+'회'):row('출금 후 잔액',won(p.balance-p.amount)))+(operation!=='transfer-confirm'?'<p class="form-help">등록만으로 출금하지 않습니다. 실행일에 선택한 계좌 잔액이 부족하면 해당 회차를 건너뜁니다.</p>':'');
  if(operation==='savings-open-confirm')html+=savingsChatRows({...p,sourceAccount:null});
  if(p.serviceLabel)html+=row('적용할 업무',esc(p.serviceLabel))+row('기존 연결 계좌',esc(p.previousAccount.name))+row('변경 사유',esc(p.reason));
  if(p.bills)html+=p.bills.map(b=>row(esc(b.name),won(b.amount))+row('청구 번호·납기일',esc(b.reference)+' · '+esc(b.dueDate))+(b.sourceAccount?row('출금 계좌',esc(b.sourceAccount.name))+row('자동 납부 예약',b.plannedAutomatic?'등록 후 모의 납기일에 1회 예약':esc(b.autoPayHoldReason))+row('기관별 월 승인 한도',won(b.monthlyLimit)):'')).join('');
  if(p.alertRules)html+=row('함께 중지할 맞춤 알림',p.alertRules.length+'개')+p.alertRules.map(r=>row(esc(r.name),'발생 이력 보존 · 조건 중지')).join('')+'<p class="form-help">이 계좌를 해지하면 해당 계좌의 활성 맞춤 알림을 중지합니다. 기존 발생 기록은 보존합니다.</p>';
  if(p.source){
    html+=row('원본 파일',esc(p.source.filename))+row('원본 파일 지문',`<code class="bill-code">${esc(p.source.sourceId)}</code>`);
    if(operation==='bill-correction-confirm'){
      html+=row('정정 대상',esc(p.replacement.reference))+row('청구 금액',won(p.previous.amount)+' → '+won(p.replacement.amount))+
        row('납기일',esc(p.previous.dueDate)+' → '+esc(p.replacement.dueDate))+row('이전 메모',esc(p.previous.memo||'없음'))+
        row('정정 메모',esc(p.replacement.memo||'없음'))+row('사유',esc(p.reason))+
        (p.scheduledDate?row('취소할 예약일',esc(p.scheduledDate)):'');
      if(p.impact){
        html+=row('미납·예약 합계 예상',won(p.impact.unpaidBefore)+' → '+won(p.impact.unpaidAfter));
        if(p.impact.scheduledAccount){
          html+=row('예정 출금에서 빠질 금액',won(p.impact.scheduledOutflowRemoved)+' · '+esc(p.impact.scheduledAccount.name));
        }
      }
    }else{
      html+=row('새 청구서 / 중복',p.newCount+'건 / '+p.duplicateCount+'건')+row('자동 납부 예약',p.autoReservedCount+'건')+
        `<p class="form-help">${esc(p.sourceNotice)}</p>`;
    }
  }
  if(p.connection)html+=billConnectionPreviewRows(p);
  if(p.bill)html+=row('청구서',esc(p.bill.name))+row('청구 번호',esc(p.bill.reference))+row('납부 금액',won(p.bill.amount))+row('청구 납기일',esc(p.bill.dueDate));
  if(p.fromAccount)html+=row('출금 계좌',esc(p.fromAccount.name))+row('입금 계좌',esc(p.toAccount.name))+row('이동 금액',won(p.amount))+row('이동 후 출금 계좌',won(p.fromBalanceAfter))+row('이동 후 입금 계좌',won(p.toBalanceAfter))+(p.memo?row('메모',esc(p.memo)):'');
  if(p.account)html+=row('대상 계좌',esc(p.account.name))+row('시연 계좌번호',esc(p.account.number))+row('현재 잔액',won(p.account.balance));
  if(p.sourceAccount)html+=row(operation==='savings-link-confirm'?'새 납입·지급 계좌':operation?.startsWith('goal-')?'돈을 주고받을 계좌':'출금 계좌',esc(p.sourceAccount.name)+' · '+esc(p.sourceAccount.number));
  if(operation==='savings-link-confirm')html+=row('현재 연결 계좌',esc(p.previousAccount.name)+' · '+esc(p.previousAccount.number))+row('변경 사유',esc(p.reason));
  if(p.goal)html+=row('목표',esc(p.goal.name))+row('현재 모은 돈',won(p.goal.balance))+row('목표 금액',won(p.goal.target));
  if(operation?.startsWith('goal-move'))html+=row('처리 방향',p.direction==='deposit'?'입출금계좌에서 목표저축으로 모으기':'목표저축에서 입출금계좌로 꺼내기')+row('이동 금액',won(p.amount))+row('처리 후 목표저축',won(p.goalBalanceAfter))+row('처리 후 입출금계좌',won(p.accountBalanceAfter));
  if(operation?.startsWith('goal-auto')){
    if(p.previousPlan)html+=row('이전 자동모으기',esc(p.previousPlan.status)+' · '+won(p.previousPlan.amount)+' · '+esc(p.previousPlan.sourceAccount.name)+' · '+esc(p.previousPlan.nextDate||'예정 없음'));
    if(!operation.startsWith('goal-auto-stop'))html+=row('매달 모을 금액',won(p.amount))+row('첫 모으기 / 마지막 예정일',esc(p.firstDate)+' / '+esc(p.lastDate))+row('최대 시도 횟수·금액',p.remainingRuns+'회 · '+won(p.maximumTotal))+row('실제 모을 수 있는 최대액',won(Math.min(p.maximumTotal,p.goal.remaining)))+'<p class="form-help">잔액 부족은 해당 회차를 건너뜁니다. 마지막 회차는 목표 잔여액만 모읍니다. 다른 계좌에서 대신 출금하지 않습니다. 등록·변경만으로 출금하지 않습니다.</p>';
    html+=row('사유',esc(p.reason));
  }
  if(p.name)html+=row('이름',esc(p.name));
  if(p.target)html+=row('목표 금액',won(p.target))+row('목표일',esc(p.targetDate));
  if(p.initialBalance===0)html+=row('시작 잔액','0원 · 아직 출금하지 않음');
  if(operation?.startsWith('bill-pay'))html+=row('납부 방법',p.scheduledDate?'예약 · '+esc(p.scheduledDate):'지금 납부')+row('현재 출금 계좌 잔액',won(p.sourceAccount.balance));
  return html+(p.notice?`<p class="form-help">${esc(p.notice)}</p>`:'');
}
function everydayApproval(p){
  return `<section class="everyday-preview" aria-label="업무 미리보기"><h2>${esc(everydayLabel(p.operation))} 내용 확인</h2>${everydayRows(p,p.operation)}<div class="buttons">${btn(everydayLabel(p.operation)+' 확정','everyday-confirm',true)}${btn('미리보기 닫기','dismiss-preview')}</div></section>`;
}
function checkingConnections(a,d){
  if(!d)return '';
  const groups=d.groups.map(g=>`<details data-connection-group="${esc(g.code)}"><summary>${esc(g.label)} · ${g.count}건</summary><p>${esc(g.message)}</p>${g.items.map(i=>row(esc(i.name),(i.amount!=null?won(i.amount)+' · ':'')+esc(i.date||i.status||'연결 중'))).join('')}${g.olderItemsOmitted?'<p class="muted">연결 항목 중 20건만 표시했습니다. 관리 화면에서 전체 연결을 확인하세요.</p>':''}${g.action?btn(g.label+' 관리로 이동',g.action):''}</details>`).join('');
  return panel('이 계좌의 연결 업무·해지 전 확인',`<div data-account-connections="${esc(a.id)}">${row('현재 해지 가능 여부',d.isClosed?'이미 해지한 계좌':d.canClose?'해지 미리보기 가능':'먼저 확인할 연결 '+d.blockingGroupCount+'종')}${groups||'<p class="muted">해지를 막는 연결 업무가 없습니다.</p>'}${d.alertsToStop.length?row('해지 시 함께 중지할 맞춤 알림',d.alertsToStop.length+'개')+d.alertsToStop.map(r=>row(esc(r.name),'발생 이력 보존')).join(''):''}<p class="form-help">${esc(d.notice)}</p><div class="buttons">${btn('연결 업무 새로 확인','everyday-detail:'+a.id)}${d.canClose?btn('계좌 해지 미리보기','everyday-preview:checking-close|'+a.id):''}</div></div>`);
}
function goalAutomatic(g){
  const a=g.automatic,active=a?.status==='진행 중';
  const draft=pending?.type==='everyday'&&pending.operation==='goal-auto-confirm'&&pending.goal?.id===g.id?pending:null;
  const sourceId=draft?.accountId||a?.accountId;
  let html=`<div class="goal-auto-summary" data-goal-auto="${esc(g.id)}"><h3>매달 자동모으기</h3>`+row('자동모으기 상태',esc(a?.status||'미등록'));
  if(a)html+=row('승인 출금 계좌',esc(a.sourceAccount.name)+' · '+esc(a.sourceAccount.number))+row('매달 모을 금액',won(a.amount))+row('다음 모으기',esc(a.nextDate||'예정 없음'))+row('남은 시도 횟수',a.remainingRuns+'회')+(a.stopReason?row('중지 사유',esc(a.stopReason)):'')+(a.lastResult?row('최근 결과',esc(a.lastResult.date)+' · '+esc(a.lastResult.status)+' · '+won(a.lastResult.amount)):'');
  html+=`<p class="form-help">월말 날짜는 해당 월의 마지막 날로 보정합니다. 잔액 부족 회차는 재시도하지 않으며, 목표 잔여액까지만 모읍니다. 목표액·목표일 변경 시 자동 중지하고 다시 승인받습니다.</p>`;
  if(g.status!=='종료'&&g.remaining)html+=`<details ${draft?'open':''}><summary>${a?'자동모으기 조건 변경·재등록':'매달 자동모으기 등록'}</summary><form data-form="everyday-goal-auto" data-id="${esc(g.id)}" data-revision="${a?.revision||0}"><label>자동모으기 출금 계좌<select name="accountId" required>${sourceId&&!state.checking.accounts.some(c=>c.id===sourceId&&c.status==='사용 중')?'<option value="" selected disabled>해지한 계좌 · 새 출금 계좌 선택</option>':''}${checkingOptions(sourceId)}</select></label><label>매달 모을 금액 (원)<input name="amount" type="number" min="1" max="100000000" step="1" required value="${draft?.amount||a?.amount||Math.min(g.remaining,g.suggestedMonthly)}"></label><label>첫 모으기 날짜<input name="firstDate" type="date" min="${mockDayAfter(1)}" max="${mockDayAfter(365)}" value="${draft?.firstDate||a?.nextDate||mockDayAfter(1)}" required></label><label>남은 시도 횟수<input name="remainingRuns" type="number" min="1" max="60" step="1" value="${draft?.remainingRuns||a?.remainingRuns||1}" required></label><label>등록·변경 사유<input name="reason" maxlength="240" required value="${esc(draft?.reason||'')}"></label><button>자동모으기 미리보기</button></form></details>`;
  if(g.status!=='종료'&&(active||a?.status==='재확인 필요'))html+=`<form data-form="everyday-goal-auto-stop" data-id="${esc(g.id)}" data-revision="${a.revision}"><label>자동모으기 중지 사유<input name="reason" maxlength="240" required></label><button>자동모으기 중지 미리보기</button></form>`;
  return html+'</div>';
}
function goalAutomaticHistory(h){
  const rows=h.items.map(e=>`<article class="everyday-history" data-auto-sequence="${e.sequence}" tabindex="-1"><div class="section-heading"><h3>${esc(e.kind)} · ${esc(e.status||e.plan.status)}</h3><span>${esc(e.date||date(e.at))}</span></div>${e.amount?row('시도 금액',won(e.amount)):''}${e.goalAfter!=null?row('실행 후 목표저축',won(e.goalAfter)):''}<details><summary>당시 승인 조건과 사유</summary>${row('승인 출금 계좌',esc(e.plan.sourceAccount.name)+' · '+esc(e.plan.sourceAccount.number))}${row('승인 조건',won(e.plan.amount)+' · '+esc(e.plan.firstDate)+' 시작 · '+e.plan.totalRuns+'회')}${row('승인 목표액·목표일',won(e.plan.approvedTarget)+' · '+esc(e.plan.approvedTargetDate))}${e.reason?row('사유',esc(e.reason)):''}${e.previous?row('이전 조건',esc(e.previous.status)+' · '+won(e.previous.amount)+' · '+esc(e.previous.sourceAccount.name)+' · '+esc(e.previous.firstDate)+' 시작'):''}</details></article>`).join('');
  return panel('자동모으기 승인·실행 이력',rows+(h.nextBeforeSequence?btn('이전 자동모으기 이력 더 보기','everyday-goal-auto-older:'+h.nextBeforeSequence):'')||'<p class="muted">자동모으기 이력이 없습니다.</p>');
}

function incomingReceiptButton(id){return btn('입금 확인증 열기','incoming-receipt:'+encodeURIComponent(id));}
function internalOutgoingReceiptList(items){
  return (items||[]).map(item=>row(esc(item.day)+' · '+won(item.amount),btn('보낸 이체 확인증 열기','receipt:'+esc(item.id)))).join('');
}
function incomingReceiptList(items){
  return (items||[]).map(item=>row(esc(item.day)+' · '+won(item.amount),incomingReceiptButton(item.id))).join('');
}
function everydayHistory(rows){
  return rows.length?rows.map(r=>`<article class="everyday-history">${row(esc(r.name),(r.direction==='credit'?'+':'−')+won(r.amount))}<small>${date(r.at)} · ${esc(r.mockDate||'')} · ${esc(r.status)}</small>${r.memo?`<p>${esc(r.memo)}</p>`:''}${r.kind==='internal-transfer'?incomingReceiptButton(r.id):''}</article>`).join(''):'<p class="muted">아직 거래가 없습니다.</p>';
}
function billMonth(bill){
  return bill.billingMonth||bill.reference.match(/\d{4}-\d{2}$/)?.[0]||'';
}
function billFilterRows(bills,shown){
  const months=[...new Set(bills.map(billMonth).filter(Boolean))].sort().reverse();
  return `<form data-form="everyday-bill-filters">
    <label>청구월 필터<select name="month">${options({'':'전체 청구월',...Object.fromEntries(months.map(month=>[month,month]))},billFilters.month)}</select></label>
    <label>납부 상태 필터<select name="status">${options({'':'전체 상태','미납':'미납','예약 중':'예약 중','납부 실패':'납부 실패','납부 완료':'납부 완료'},billFilters.status)}</select></label>
    <button>청구서 필터 적용</button></form><p role="status">청구서 ${shown.length} / ${bills.length}건</p>`;
}
function everydayPage(){
  const preview=pending?.type==='everyday'?everydayApproval(pending):'';
  const nav=everydayNavigation();
  if(page==='납부 기관 연결')return billConnectionsPage(preview,nav);
  if(page==='청구서 원본'&&billSource)return billSourcePage(nav);
  if(page==='출금 계좌 연결')return fundingPage(preview,nav);
  if(page==='입출금계좌 관리'){
    const accounts=state.checking.accounts;
    return heading('입출금계좌 관리')+nav+portfolioSummary()+`<p class="form-help">${esc(state.checking.notice)}</p><div class="everyday-grid">`+accounts.map(a=>`<section data-checking-id="${esc(a.id)}"><div class="section-heading"><h2>${esc(a.name)}</h2><span class="status-tag">${a.status==='해지 완료'?'해지':a.isDefault?'기본 계좌':a.isLinked?'연결 계좌':'사용 중'}</span></div><p class="everyday-number">${esc(a.number)}</p><p class="everyday-balance">${won(a.balance)}</p><div class="buttons">${btn('계좌 내역','everyday-detail:'+a.id)}${a.status==='사용 중'&&!a.isDefault?btn('기본 계좌로 선택','everyday-preview:checking-default|'+a.id):''}${!a.isLinked&&a.status==='사용 중'?btn('계좌 해지 미리보기','everyday-preview:checking-close|'+a.id):''}</div></section>`).join('')+`</div>`+preview+`<div class="everyday-grid">`+panel('입출금계좌 추가',`<p>연결 계좌 포함 최대 5개를 사용할 수 있습니다. 새 계좌는 잔액 0원으로 시작합니다.</p><form data-form="everyday-open"><label>새 계좌 이름<input name="name" maxlength="40" required placeholder="예: 생활비 통장"></label><button>계좌 개설 미리보기</button></form>`)+panel('내 계좌 사이 이동',`<form data-form="everyday-move"><label>출금 계좌<select name="fromAccountId">${checkingOptions()}</select></label><label>입금 계좌<select name="toAccountId">${checkingOptions(accounts.find(a=>!a.isLinked&&a.status==='사용 중')?.id)}</select></label><label>이동 금액 (원)<input name="amount" type="number" min="1" max="100000000" step="1" required></label><label>메모 (선택)<input name="memo" maxlength="40"></label><p class="form-help">내 계좌 이동은 외부 이체가 아니며 입출금계좌 합계는 그대로입니다.</p><button class="primary">계좌 이동 미리보기</button></form>`)+`</div>`;
  }
  if(page==='입출금계좌 내역'&&checkingDetail){
    const a=checkingDetail.account;
    return heading('입출금계좌 내역')+nav+panel(esc(a.name),row('시연 계좌번호',esc(a.number))+row('잔액',won(a.balance))+row('상태',esc(a.status))+btn('계좌번호 복사','everyday-copy:'+a.id)+btn('이 계좌 잔액증명서','everyday-statement:'+a.id)+(a.status==='사용 중'&&!a.isLinked?`<form data-form="everyday-rename" data-id="${esc(a.id)}" data-revision="${a.revision}"><label>계좌 이름<input name="name" required maxlength="40" value="${esc(a.name)}"></label><button>계좌 이름 저장</button></form>`:'')+`<p class="form-help">${esc(checkingDetail.notice)}</p>`)+preview+checkingConnections(a,checkingDetail.connections)+panel('이 계좌의 거래내역',everydayHistory(checkingDetail.ledger.transactions)+(checkingDetail.ledger.nextOffset!==null?'<p>최근 50건입니다. 계좌 메뉴의 거래 필터에서 이전 내역을 볼 수 있습니다.</p>':''));
  }
  if(page==='납부'){
    const d=billsData,bills=d?.bills||[];
    const shown=bills.filter(bill=>billFocusId?bill.id===billFocusId:
      (!billFilters.month||billMonth(bill)===billFilters.month)&&(!billFilters.status||bill.status===billFilters.status));
    const filters=billFocusId?btn('기존 필터 결과 보기','everyday-bill-clear-focus'):billFilterRows(bills,shown);
    return heading('납부')+nav+panel('나의 가상 청구서',row('전체 미납·예약 금액 합계',won(d?.unpaidTotal||0))+filters+btn('기관 연결·CSV 가져오기','page:납부 기관 연결')+btn('이번 달 가상 청구서 불러오기','everyday-preview:bill-import',true)+`<p class="form-help">${esc(d?.notice)}</p><p>모의 기준일 ${esc(state.clockDate)} · 전기요금 45,000원 / 통신요금 55,000원 / 관리비 120,000원의 예시를 불러옵니다.</p>`)+preview+`<div class="everyday-grid">` +shown.map(b=>`<section data-bill-id="${esc(b.id)}"><div class="section-heading"><h2>${esc(b.name)}</h2><span class="status-tag">${esc(b.status)}${b.overdue?' · 납기 경과':''}</span></div>${row('청구 금액',won(b.amount))}${row('청구 번호',esc(b.reference))}${row('청구 납기일',esc(b.dueDate))} ${billProofRows(b)}${billCorrectionRows(b)}${b.status==='납부 완료'?btn('가상 납부 확인증','everyday-receipt:'+b.id):b.status==='예약 중'?row('예약 출금일',esc(b.scheduledDate))+btn('예약 납부 취소 미리보기','everyday-preview:bill-stop|'+b.id):`<form data-form="everyday-bill-pay" data-id="${esc(b.id)}"><label>출금 계좌<select name="accountId">${checkingOptions(b.accountId)}</select></label><label>예약일 (비워 두면 지금 납부)<input name="scheduledDate" type="date" min="${mockDayAfter(1)}" max="${mockDayAfter(365)}"></label>${b.failure?`<p class="form-help">${esc(b.failure)}</p>`:''}<button>납부 내용 미리보기</button></form>`}${b.attempts.length?`<details><summary>납부·예약 이력</summary>${b.attempts.map(a=>row(esc(a.date),esc(a.status))).join('')}</details>`:''}</section>`).join('')+`</div>`+(!bills.length?panel('아직 청구서가 없습니다','<p>이번 달 예시 청구서를 불러온 뒤 금액과 계좌를 확인해 납부하세요.</p>'):!shown.length?panel('조건에 맞는 청구서가 없습니다','<p>청구월이나 납부 상태를 바꿔 보세요.</p>'):'');
  }
  if(page==='납부 확인증'&&billReceipt){
    const r=billReceipt;
    return heading('납부 확인증')+nav+`<section class="receipt"><h2>가상 납부 확인증</h2>${row('납부 항목',esc(r.name))}${row('청구 번호',esc(r.reference))}${row('납부 금액',won(r.amount))}${row('출금 계좌',esc(r.sourceAccount.name))}${row('시연 계좌번호',esc(r.sourceAccount.number))}${row('납부 기준일',esc(r.paidDate))}${row('처리 시각',date(r.at))}${row('납부 방식',r.automatic?'예약일 실행':'즉시 납부')}${row('납부 후 계좌 잔액',won(r.balanceAfter))}${billProofRows(r)}${billReceiptCorrectionRows(r.correctionSummary,r.sourceId)}<p class="form-help">${esc(r.notice)}</p><p class="document-id">납부 ID ${esc(r.id)}</p>${btn('인쇄·PDF 저장','print')}</section>`;
  }
  if(page==='목표저축'){
    const d=state.goals;
    return heading('목표저축')+nav+panel('차곡차곡 모으는 나의 목표',row('보관 중인 가상 금액',won(d.heldTotal))+`<p class="form-help">${esc(d.notice)}</p>`)+preview+`<div class="everyday-grid">`+d.goals.map(g=>`<section data-goal-id="${esc(g.id)}"><div class="section-heading"><h2>${esc(g.name)}</h2><span class="status-tag">${esc(g.status)}${g.overdue?' · 목표일 경과':''}</span></div>${row('모은 금액 / 목표',won(g.balance)+' / '+won(g.target))}<progress max="100" value="${g.progressPercent}" aria-label="${esc(g.name)} 목표 달성률"></progress>${row('달성률',g.progressPercent+'%')}${row('목표일',esc(g.targetDate))}${row('목표까지 남은 금액',won(g.remaining))}${row('매달 자동모으기',esc(g.automatic?.status||'미등록')+(g.automatic?.nextDate?' · '+esc(g.automatic.nextDate):''))}${g.status!=='종료'?row('월 권장액 · 자동 납입 아님',won(g.suggestedMonthly))+`<form data-form="everyday-goal-move" data-id="${esc(g.id)}"><label>처리 방향<select name="direction"><option value="deposit" ${!g.remaining?'disabled':''}>목표에 모으기</option><option value="withdraw" ${!g.remaining?'selected':''}>계좌로 꺼내기</option></select></label><label>돈을 주고받을 입출금계좌<select name="accountId">${checkingOptions()}</select></label><label>이동 금액 (원)<input name="amount" type="number" min="1" max="100000000" step="1" required></label><button>목표 금액 이동 미리보기</button></form>`:''}<div class="buttons">${btn('목표 상세·거래내역','everyday-goal-detail:'+g.id)}${g.status!=='종료'&&g.balance===0?btn('목표 종료 미리보기','everyday-preview:goal-close|'+g.id):''}</div></section>`).join('')+`</div>`+panel('새 목표저축',`<form data-form="everyday-goal-open"><div class="form-grid"><label>목표 이름<input name="name" required maxlength="40" placeholder="예: 여행 자금"></label><label>목표 금액 (원)<input name="target" type="number" min="1" max="100000000" step="1" required></label><label>목표일<input name="targetDate" type="date" min="${mockDayAfter(1)}" max="${mockDayAfter(3650)}" value="${mockDayAfter(180)}" required></label></div><button>목표 만들기 미리보기</button></form>`);
  }
  if(page==='목표저축 내역'&&goalDetail){
    const g=goalDetail.goal;
    return heading('목표저축 내역')+nav+panel(esc(g.name),row('모은 금액 / 목표',won(g.balance)+' / '+won(g.target))+row('목표일',esc(g.targetDate))+row('상태',esc(g.status))+(g.status!=='종료'?`<form data-form="everyday-goal-edit" data-id="${esc(g.id)}" data-revision="${g.revision}"><label>목표 이름<input name="name" maxlength="40" required value="${esc(g.name)}"></label><label>목표 금액 (원)<input name="target" type="number" min="${Math.max(1,g.balance)}" max="100000000" step="1" required value="${g.target}"></label><label>목표일<input name="targetDate" type="date" min="${mockDayAfter(1)}" max="${mockDayAfter(3650)}" required value="${esc(g.targetDate)}"></label><button>목표 조건 저장</button></form>`:''))+preview+panel('매달 모으는 나의 목표',goalAutomatic(g))+goalAutomaticHistory(goalDetail.automaticHistory)+panel('모으기·꺼내기 내역',everydayHistory(goalDetail.history))+panel('목표 조건 변경 이력',g.changes.length?g.changes.slice().reverse().map(c=>row(date(c.at),esc(c.after.name)+' · '+won(c.after.target)+' · '+esc(c.after.targetDate))).join(''):'<p class="muted">조건 변경 기록이 없습니다.</p>');
  }
  if(page==='만기 알림'){
    const d=maturityData;if(!d)return heading('만기 알림')+nav;
    return heading('만기 알림')+nav+panel('미리 챙기는 예·적금 만기',`<form data-form="everyday-maturity"><label class="check-label"><input type="checkbox" name="enabled" ${d.settings.enabled?'checked':''}>만기 전 앱 알림 사용</label><fieldset><legend>알림을 받을 시점</legend>${[30,7,1].map(day=>`<label class="check-label"><input type="checkbox" name="leadDays" value="${day}" ${d.settings.leadDays.includes(day)?'checked':''}>${day}일 전</label>`).join('')}</fieldset><button>만기 알림 설정 저장</button></form><p class="form-help">${esc(d.notice)}</p>${!d.appNotificationsEnabled?'<p class="form-help">앱 전체 알림이 꺼져 있습니다. 도달 기록만 남기며 알림함에는 보내지 않습니다.</p>'+btn('앱 알림 설정','page:설정'):''}`)+panel('다가오는 만기',d.upcoming.length?d.upcoming.map(r=>`<article class="everyday-history">${row(esc(r.nickname||r.name),esc(r.maturityDate)+' · '+r.daysRemaining+'일 남음')}${row('현재 원금',won(r.principal))}${btn('계약·납입 일정','savings-detail:'+r.id)}</article>`).join(''):'<p class="muted">운용 중인 예적금이 없습니다.</p>')+panel('만기 알림 도달 기록',d.events.length?d.events.map(e=>`<article class="everyday-history">${row(esc(e.name),e.leadDays+'일 전')}${row('알림 기준일 / 만기일',esc(e.alertDate)+' / '+esc(e.maturityDate))}<small>${e.suppressed?'앱 전체 알림이 꺼져 있어 전송하지 않음':'앱 알림 생성'} · 기록 ${date(e.at)}</small></article>`).join(''):'<p class="muted">아직 도달한 알림이 없습니다.</p>');
  }
  return heading(page)+nav;
}
async function everydayAction(name,id){
  if(name==='everyday-protection'){
    pending={type:'everyday',operation:'internal-protection-confirm',...await api('internal-protection-preview',{enabled:!state.internalProtectionEnabled})};
    return render();
  }
  if(name==='everyday-bill-clear-focus'){billFocusId=undefined;return renderProductDestination();}
  if(name==='everyday-bill-open-item'){
    const data=await api('bill-list');
    if(!data.bills.some(bill=>bill.id===id))throw new Error('이 고객의 납부 목록에서 청구서를 찾을 수 없습니다.');
    billsData=data;
    billFocusId=id;
    pending=undefined;
    page='납부';
    if(mobileView.matches)chatOpen=false;
    renderProductDestination();
    const title=main.querySelector(`[data-bill-id="${CSS.escape(id)}"] h2`);
    if(title){title.tabIndex=-1;title.focus();}
    return;
  }
  if(['everyday-bill-sync','everyday-bill-source','everyday-bill-template','everyday-bill-correction-template','everyday-bill-download'].includes(name))return billConnectionAction(name,id);
  if(name==='everyday-confirm'){
    if(!pending||!['everyday','chat-everyday'].includes(pending.type))throw new Error('미리보기를 다시 생성해 주세요.');
    const {operation,id:previewId}=pending;
    let result;
    try{result=await api(operation,{id:previewId});}
    catch(error){
      if(operation==='schedule-update-confirm'&&error.status===409){
        pending=undefined;completionNotice={page,title:'최신 예약 조건을 다시 확인해 주세요',detail:error.message};return refresh();
      }
      if(operation==='savings-link-confirm'&&error.status===409){
        pending=undefined;completionNotice={page,title:'최신 연결 계좌를 다시 확인해 주세요',detail:error.message};return refresh();
      }
      if(operation==='checking-close-confirm'&&error.status===409){
        pending=undefined;completionNotice={page,title:'계좌 해지 조건을 다시 확인해 주세요',detail:error.message};return refresh();
      }
      if(operation!=='bill-correction-confirm'||error.status!==409||!pending.source?.content)throw error;
      const {invoiceId,invoiceRevision,source,reason}=pending;
      let preview;
      try{
        preview=await api('bill-correction-preview',{id:invoiceId,revision:invoiceRevision,
          filename:source.filename,content:source.content,reason});
      }catch(refreshError){
        if(refreshError.status!==409&&refreshError.status!==404)throw refreshError;
        pending=undefined;
        completionNotice={page,title:'최신 청구서를 확인해 주세요',detail:refreshError.message};
        return refresh();
      }
      pending={type:'everyday',operation,...preview};
      completionNotice={page,title:'정정 미리보기를 갱신했습니다',detail:'갱신된 미납 합계를 확인한 뒤 새로 승인해 주세요.'};
      render();
      const title=main.querySelector('.everyday-preview h2');
      if(title){title.tabIndex=-1;title.focus();}
      return;
    }
    pending=undefined;
    if(operation==='internal-transfer-confirm'){
      internalTransferDraft={};
      completionNotice={page,title:'온결은행 내부 이체 완료',detail:result.recipient+' · '+won(result.amount),label:'이체확인증',action:'receipt:'+result.id};
      return refresh();
    }
    if(operation==='card-dispute-confirm'){
      completionNotice={page,title:'카드 결제 이의제기를 접수했습니다',detail:'문의 화면에서 자료 요청과 답변을 확인할 수 있습니다.',label:'문의 화면 열기',action:'page:고객 문의'};
      return refresh();
    }
    completionNotice={page,title:everydayLabel(operation)+' 처리 완료',detail:operation==='schedule-update-confirm'?'예약 1건의 조건을 변경했습니다. 지금은 출금하지 않았으며 다른 회차와 이전 등록·변경 기록을 보존했습니다.':operation==='savings-link-confirm'?'앞으로의 납입·지급 계좌를 변경했습니다. 지금은 돈을 옮기지 않았으며 기존 계약·출금 기록은 보존했습니다.':operation==='extra-card-close-confirm'?'추가 카드의 새 결제·설정 변경을 중지했습니다. 기존 결제와 원 계좌 취소·환급 이력은 보존했습니다.':operation==='checking-open-confirm'?result.name+' · 시연 계좌번호 '+result.number:operation==='goal-auto-confirm'?'매달 자동모으기 조건을 승인했습니다. 아직 출금하지 않았습니다.':operation==='goal-auto-stop-confirm'?'앞으로의 자동모으기를 중지했습니다. 기존 실행 이력은 보존했습니다.':operation==='bill-correction-confirm'?'정정본을 저장했습니다. 납부하려면 새로 승인해 주세요.':operation==='checking-close-confirm'?`계좌를 해지하고 맞춤 알림 ${result.disabledAlertIds?.length||0}개를 중지했습니다. 기존 발생 기록은 보존했습니다.`:['bill-sync-confirm','bill-csv-confirm'].includes(operation)?`신규 ${result.count}건 · 중복 ${result.duplicateCount}건 · 자동 예약 ${result.autoReserved}건. 지금은 출금하지 않았습니다.`:['schedule-confirm','recurring-confirm'].includes(operation)?'승인한 계좌의 이체 일정을 등록했습니다. 아직 출금하지 않았습니다.':result.status==='예약 중'?'예약을 등록했습니다. 아직 출금하지 않았습니다.':'계좌 잔액과 거래내역에서 처리 결과를 확인하세요.'};
    return refresh();
  }
  if(name==='everyday-preview'){
    const [operation,recordId]=id.split('|');
    pending={type:'everyday',operation:operation+'-confirm',...await api(operation+'-preview',recordId?{id:recordId}:{})};
    render();main.querySelector('.everyday-preview')?.scrollIntoView({block:'center'});return;
  }
  if(name==='everyday-copy'){
    const a=state.checking.accounts.find(a=>a.id===id);await navigator.clipboard.writeText(a.number);
    completionNotice={page,title:'시연 계좌번호를 복사했습니다',detail:'실제 계좌번호가 아닌 OG-DEMO 시연 번호입니다.'};return render();
  }
  if(name==='everyday-statement'){statement=await api('statement',{kind:'balance',accountId:id});page='계좌 서류';chatOpen=false;return renderProductDestination();}
  if(name==='everyday-detail'){pending=undefined;checkingDetail=await api('checking-detail',{id});page='입출금계좌 내역';}
  if(name==='everyday-goal-auto-older'){const h=await api('goal-auto-history',{id:goalDetail.goal.id,beforeSequence:Number(id)});goalDetail.automaticHistory={items:[...goalDetail.automaticHistory.items,...h.items],nextBeforeSequence:h.nextBeforeSequence};render();if(h.items.length)main.querySelector('[data-auto-sequence="'+h.items[0].sequence+'"]')?.focus();return;}
  if(name==='everyday-goal-detail'){pending=undefined;goalDetail=await api('goal-detail',{id});page='목표저축 내역';}
  if(name==='everyday-receipt'){billReceipt=await api('bill-receipt',{id});page='납부 확인증';}
  if(mobileView.matches)chatOpen=false;
  renderProductDestination();
}
async function everydayForm(form,data){
  let operation,payload;
  const id=form.dataset.id,revision=Number(form.dataset.revision);
  switch(form.dataset.form){
    case 'everyday-extra-card-open':
    case 'everyday-extra-card-update':
      operation=form.dataset.form.slice(9);payload={name:data.get('name'),accountId:data.get('accountId'),limit:Number(data.get('limit'))};
      if(id)Object.assign(payload,{id,locked:data.has('locked')});
      break;
    case 'everyday-schedule-update':operation='schedule-update';payload={id,revision,sourceAccountId:data.get('sourceAccountId'),amount:Number(data.get('amount')),scheduledDate:data.get('scheduledDate'),reason:data.get('reason')};break;
    case 'everyday-savings-link':operation='savings-link';payload={id,revision,accountId:data.get('accountId'),reason:data.get('reason')};break;
    case 'everyday-extra-card-pay':operation='extra-card-pay';payload={id,merchant:data.get('merchant'),amount:Number(data.get('amount'))};break;
    case 'everyday-extra-card-close':operation='extra-card-close';payload={id,reason:data.get('reason')};break;
    case 'everyday-internal-schedule':operation='internal-schedule';payload={accountNumber:data.get('accountNumber').trim().toUpperCase(),sourceAccountId:data.get('sourceAccountId'),firstDate:data.get('firstDate'),runs:Number(data.get('runs')),amount:Number(data.get('amount'))};break;
    case 'everyday-internal-recipient-trust':operation='internal-recipient-trust';payload={accountNumber:data.get('accountNumber').trim().toUpperCase(),amount:1,...(data.get('payeeId')?{payeeId:data.get('payeeId')}:{})};break;
    case 'everyday-internal-transfer':{
      operation='internal-transfer';
      const accountNumber=data.get('accountNumber').trim().toUpperCase();
      payload={sourceAccountId:data.get('sourceAccountId'),accountNumber,amount:Number(data.get('amount')),memo:data.get('memo')||''};
      if(accountNumber===internalTransferDraft.accountNumber&&internalTransferDraft.payeeId)payload.payeeId=internalTransferDraft.payeeId;
      internalTransferDraft=payload;
      break;
    }
    case 'everyday-card-controls':operation='card-controls';payload={online:data.has('online'),overseas:data.has('overseas'),perPayment:Number(data.get('perPayment'))};break;
    case 'everyday-card-dispute':operation='card-dispute';payload={id,reason:data.get('reason')};break;
    case 'everyday-bill-filters':
      billFilters={month:data.get('month'),status:data.get('status')};
      return render();
    case 'everyday-bill-open':operation='bill-connection-open';payload={...billConnectionFields(data),billerId:data.get('billerId'),customerNumber:data.get('customerNumber'),registryRevision:billConnectionsData.registryRevision};break;
    case 'everyday-bill-update':operation='bill-connection-update';payload={...billConnectionFields(data),id,revision};break;
    case 'everyday-bill-stop':operation='bill-connection-stop';payload={id,revision,reason:data.get('reason')};break;
    case 'everyday-bill-correction':
    case 'everyday-bill-csv': {
      const file=data.get('csv');
      if(!file?.size||file.size>65536||!file.name.toLowerCase().endsWith('.csv'))throw new Error('CSV 파일을 64KB 이내로 선택해 주세요.');
      operation=form.dataset.form==='everyday-bill-correction'?'bill-correction':'bill-csv';
      payload={filename:file.name,content:await readFileBase64(file)};
      if(operation==='bill-correction')Object.assign(payload,{id,revision,reason:data.get('reason')});
      break;
    }
    case 'everyday-funding':operation='funding-change';payload={service:form.dataset.service,accountId:data.get('accountId'),revision:fundingData.revision,reason:data.get('reason')};break;
    case 'everyday-open':operation='checking-open';payload={name:data.get('name')};break;
    case 'everyday-move':operation='own-move';payload={fromAccountId:data.get('fromAccountId'),toAccountId:data.get('toAccountId'),amount:Number(data.get('amount')),memo:data.get('memo')};break;
    case 'everyday-bill-pay':operation='bill-pay';payload={id,accountId:data.get('accountId'),scheduledDate:data.get('scheduledDate')||null};break;
    case 'everyday-goal-auto':operation='goal-auto';payload={id,revision,accountId:data.get('accountId'),amount:Number(data.get('amount')),firstDate:data.get('firstDate'),remainingRuns:Number(data.get('remainingRuns')),reason:data.get('reason')};break;
    case 'everyday-goal-auto-stop':operation='goal-auto-stop';payload={id,revision,reason:data.get('reason')};break;
    case 'everyday-goal-open':operation='goal-open';payload={name:data.get('name'),target:Number(data.get('target')),targetDate:data.get('targetDate')};break;
    case 'everyday-goal-move':operation='goal-move';payload={id,accountId:data.get('accountId'),amount:Number(data.get('amount')),direction:data.get('direction')};break;
    case 'everyday-rename':await api('checking-rename',{id,revision,name:data.get('name')});return refresh();
    case 'everyday-goal-edit':await api('goal-update',{id,revision,name:data.get('name'),target:Number(data.get('target')),targetDate:data.get('targetDate')});return refresh();
    case 'everyday-maturity':{
      const leadDays=data.getAll('leadDays').map(Number);if(!leadDays.length)throw new Error('알림 시점을 하나 이상 선택해 주세요.');
      await api('maturity-settings',{enabled:data.has('enabled'),leadDays});return refresh();
    }
    default:return;
  }
  pending={type:'everyday',operation:operation+'-confirm',...await api(operation+'-preview',payload)};
  render();main.querySelector('.everyday-preview')?.scrollIntoView({block:'center'});
}
document.addEventListener('input',event=>{
  if(pending?.type==='everyday'&&event.target.closest('form[data-form^="everyday-"]')){
    pending=undefined;main.querySelector('.everyday-preview')?.remove();
  }
});

function productVersionInfo(p){return `<p class="product-version">조건 v${esc(p.version)} · ${esc(p.effectiveDate||'초기 시연 조건')}${p.availableForNew===false?' · 신규 가입/적용 중지':''}</p>`;}
async function refreshProductAdmin(){
  productAdminData=await api('product-admin-list');
  const selected=productAdminDetail||productAdminData.products[0];
  if(selected)productAdminDetail=await api('product-admin-detail',{family:selected.family,productId:selected.productId});
}
function productConditionRows(p,family){
  return productVersionInfo(p)+row('신규 판매',p.availableForNew===false?'중지':'허용')+(family==='savings'?
    row('기본 / 중도 해지 연 금리',rate(p.annualBps)+' / '+rate(p.earlyBps))+row('완납 우대',rate(p.completionBonusBps||0)+'p')+row('최소 / 최대 금액',won(p.minimum)+' / '+won(p.maximum)):
    row('즉시 할인율',rate(p.rateBps))+row('월 할인 한도',won(p.monthlyCap))+row('대상 업종',p.categories.map(c=>cardCategories[c]).join(' · ')||'없음')+row('최소 결제',won(p.minimumPayment)));
}
function productRevisionApproval(){
  if(!pending||!['product-revision','product-revision-cancel'].includes(pending.type))return '';
  const p=pending,cancel=p.type==='product-revision-cancel';
  return `<section class="product-revision-preview"><h2>${cancel?'상품 개정 예약 취소 확인':'상품 조건 개정 확인'}</h2>${cancel?
    row('대상 개정',esc(p.revision.contract.name)+' · v'+p.revision.version)+row('예정 적용일',esc(p.revision.effectiveDate)):
    row('대상 상품',esc(p.contract.name))+row('적용일',esc(p.effectiveDate)+(p.scheduled?' · 적용 예약':' · 지금 신규 조건 적용'))+`<div class="product-detail-columns"><div><h3>이전 등록 조건</h3>${productConditionRows(p.previous,p.family)}</div><div><h3>새 신규 가입/적용 조건</h3>${productConditionRows(p.contract,p.family)}</div></div>`}${row('사유',esc(p.reason))}<p class="form-help">${esc(p.notice)}</p><div class="buttons">${btn(cancel?'상품 개정 예약 취소 확정':'상품 조건 개정 확정','product-admin-confirm',true)}${btn('미리보기 닫기','dismiss-preview')}</div></section>`;
}
function productAdminPage(){
  const d=productAdminDetail,list=productAdminData;if(!d||!list)return heading('상품 조건 관리');
  const p=d.latest,family=d.family,current=d.current,savings=family==='savings';
  const input=(name,label,value,min,max,step='1')=>`<label>${label}<input name="${name}" type="number" min="${min}" max="${max}" step="${step}" required value="${value}"></label>`;
  const rateInput=(name,label,value)=>input(name,label,(value/100).toFixed(2),0,20,'0.01');
  const fields=savings?rateInput('annualBps','기본 연 금리 (%)',p.annualBps)+rateInput('earlyBps','중도 해지 연 금리 (%)',p.earlyBps)+(p.kind==='installment'?input('completionBonusBps','완납 우대 (%p)',((p.completionBonusBps||0)/100).toFixed(2),0,5,'0.01'):'')+input('minimum','최소 가입·납입 금액 (원)',p.minimum,1,100000000)+input('maximum','최대 가입·납입 금액 (원)',p.maximum,1,100000000):
    input('rateBps','즉시 할인율 (%)',(p.rateBps/100).toFixed(2),0,30,'0.01')+input('monthlyCap','모의 월 할인 한도 (원)',p.monthlyCap,0,100000)+input('minimumPayment','할인 대상 최소 결제 (원)',p.minimumPayment,1,100000000)+`<fieldset><legend>대상 업종</legend>${Object.entries(cardCategories).map(([value,label])=>`<label class="check-label"><input name="categories" type="checkbox" value="${value}" ${p.categories.includes(value)?'checked':''}>${label}</label>`).join('')}</fieldset>`;
  return heading('상품 조건 관리')+`<div class="buttons">${btn('관리자 홈','page:홈')}${btn('상품 목록 새로고침','product-admin-refresh')}</div>`+
    panel('상품 선택',`<form data-form="product-admin-select"><label>개정할 가상 상품<select name="productKey">${list.products.map(r=>`<option value="${esc(r.family+'|'+r.productId)}" ${r.family===family&&r.productId===d.productId?'selected':''}>${r.family==='savings'?'예적금':'체크카드'} · ${esc(r.current.name)} · 현재 v${r.current.version}${r.scheduledCount?' · 예약 '+r.scheduledCount+'건':''}</option>`).join('')}</select></label><button>상품 조건 불러오기</button></form><p class="form-help">모의 기준일 ${esc(d.clockDate)} · ${esc(d.notice)}</p>`)+
    panel('현재 신규 가입/적용 조건',`<h3>${esc(current.name)}</h3>${productConditionRows(current,family)}${p.version!==current.version?`<p class="form-help">적용 예정인 최신 등록 조건 v${p.version}을 아래 편집기에 불러왔습니다.</p>`:''}`)+
    productRevisionApproval()+panel('새 조건 등록',`<p class="form-help">상품 이름·종류·기간은 유지합니다. 적용일 이후 신규 계약에만 새 조건을 사용하며 기존 계약은 자동 변경하지 않습니다.</p><form data-form="product-admin-revision"><div class="form-grid">${fields}<label>적용일 (은행 모의 날짜)<input name="effectiveDate" type="date" min="${esc(d.clockDate)}" value="${esc(p.effectiveDate&&p.effectiveDate>d.clockDate?p.effectiveDate:d.clockDate)}" required></label></div><label class="check-label"><input name="availableForNew" type="checkbox" ${p.availableForNew!==false?'checked':''}>신규 가입·카드 상품 적용 허용</label><label>개정 사유<textarea name="reason" required maxlength="300" placeholder="변경 이유를 기록해 주세요."></textarea></label><button>상품 조건 개정 미리보기</button></form>`)+
    panel('등록·적용·예약 취소 이력',d.history.length?d.history.map(r=>`<article class="product-revision-history" data-revision-id="${esc(r.id)}"><div class="section-heading"><h3>v${r.version} · ${esc(r.effectiveDate)}</h3><span class="status-tag">${esc(r.status)}</span></div>${productConditionRows(r.contract,family)}${row('등록 사유',esc(r.reason))}${row('등록자 / 기록 시각',esc(r.by)+' / '+date(r.at))}${r.cancellation?row('예약 취소 사유',esc(r.cancellation.reason)):r.status==='적용 예정'?`<form data-form="product-admin-cancel" data-id="${esc(r.id)}"><label>예약 취소 사유<input name="reason" required maxlength="300"></label><button>개정 예약 취소 미리보기</button></form>`:''}</article>`).join(''):'<p class="muted">등록한 개정이 없습니다. 초기 시연 조건 v1을 사용합니다.</p>');
}
function percentageToBps(value){
  const match=String(value).match(/^(\d{1,2})(?:\.(\d{1,2}))?$/);if(!match)throw new Error('금리·할인율은 소수 둘째 자리까지 입력해 주세요.');
  return Number(match[1])*100+Number((match[2]||'').padEnd(2,'0'));
}
async function productAdminForm(form,data){
  if(form.dataset.form==='product-admin-select'){
    const [family,productId]=data.get('productKey').split('|');productAdminDetail=await api('product-admin-detail',{family,productId});pending=undefined;return renderProductDestination();
  }
  const d=productAdminDetail;let request,operation;
  if(form.dataset.form==='product-admin-cancel'){
    operation='product-revision-cancel';request={revisionId:form.dataset.id,registryRevision:d.registryRevision,reason:data.get('reason')};
  }else{
    operation='product-revision';request={family:d.family,productId:d.productId,registryRevision:d.registryRevision,effectiveDate:data.get('effectiveDate'),availableForNew:data.has('availableForNew'),reason:data.get('reason')};
    request[d.family]=d.family==='savings'?{annualBps:percentageToBps(data.get('annualBps')),earlyBps:percentageToBps(data.get('earlyBps')),completionBonusBps:data.has('completionBonusBps')?percentageToBps(data.get('completionBonusBps')):0,minimum:Number(data.get('minimum')),maximum:Number(data.get('maximum'))}:{rateBps:percentageToBps(data.get('rateBps')),monthlyCap:Number(data.get('monthlyCap')),minimumPayment:Number(data.get('minimumPayment')),categories:data.getAll('categories')};
  }
  pending={type:operation,...await api(operation+'-preview',request)};render();main.querySelector('.product-revision-preview')?.scrollIntoView({block:'center'});
}
async function productAdminAction(name){
  if(name==='product-admin-refresh'){pending=undefined;return refresh();}
  if(name==='product-admin-confirm'){
    if(!pending||!['product-revision','product-revision-cancel'].includes(pending.type))throw new Error('상품 개정 미리보기를 다시 생성해 주세요.');
    const result=await api(pending.type+'-confirm',{id:pending.id});pending=undefined;
    completionNotice={page,title:result.canceled?'상품 개정 예약을 취소했습니다':result.scheduled?'상품 조건 개정을 예약했습니다':'새 신규 가입 조건을 적용했습니다',detail:'기존 계약과 과거 거래의 조건은 유지했습니다.'};return refresh();
  }
}
document.addEventListener('input',event=>{
  if(event.target.closest('form[data-form="product-admin-revision"]')&&pending?.type==='product-revision'){
    pending=undefined;main.querySelector('.product-revision-preview')?.remove();
  }
});


function fundingChoice(service,selected){return selected||state.paymentAccounts?.[service]||'DEMO-CHECKING';}
function savingsSourceSelect(selected){return `<label>출금·납입·만기 지급 계좌<select name="sourceAccountId">${checkingOptions(fundingChoice('savings',selected))}</select></label>`;}
function fundingProjectionRows(p){return `<div class="funding-projections">${p.accountProjections.map(a=>`<article><h3>${esc(a.name)}</h3>${row('현재 잔액',won(a.currentBalance))}${row('등록 일정 반영 예상',won(a.projectedBalance))}</article>`).join('')}</div>`;}
function fundingPage(preview,nav){
 const data=fundingData;
 if(!data)return heading('출금 계좌 연결')+nav;
 return heading('출금 계좌 연결')+nav+panel('업무별로 출금 계좌를 선택하세요',`<p>${esc(data.notice)}</p><p class="form-help">다른 계좌 잔액을 자동으로 끌어오지 않습니다. 기존 계약은 각 계약/예약에서 확인하세요. 맞춤 알림의 대상 계좌는 알림 화면에서 별도로 선택합니다.</p>`)+preview+
 `<div class="funding-grid">${data.services.map(item=>panel(esc(item.label),row('현재 연결 계좌',esc(item.account.name))+row('시연 계좌번호',esc(item.account.number))+row('현재 잔액',won(item.account.balance))+`<form data-form="everyday-funding" data-service="${esc(item.service)}"><label>새로 연결할 계좌<select name="accountId">${checkingOptions(item.account.id)}</select></label><label>변경 사유<input name="reason" maxlength="200" required placeholder="예: 생활비와 저축 출금 분리"></label><button>출금 계좌 연결 미리보기</button></form>`)).join('')}</div>`+
 panel('연결 변경 이력',data.changes.length?data.changes.map(item=>`<details class="funding-history"><summary>${esc(item.serviceLabel)} · ${date(item.at)} · v${item.revision}</summary>${row('이전 연결 계좌',esc(item.before.name)+' · '+esc(item.before.number))}${row('새 연결 계좌',esc(item.after.name)+' · '+esc(item.after.number))}${row('변경 사유',esc(item.reason))}${row('변경 주체',esc(item.by))}</details>`).join(''):'<p class="muted">연결 변경 이력이 없습니다. 원래 연결 계좌를 사용합니다.</p>');
}
document.addEventListener('change',event=>{
 const field=event.target;
 if(field.name==='terms'&&field.closest('form[data-form="product-join"]')){
  productDraft.termsAcknowledged=field.checked;
  if(!field.checked)invalidateSavingsFormApproval();
  return;
 }
 if(field.name!=='sourceAccountId'||!field.closest('form[data-form="product-calculate"],form[data-form="product-join"],form[data-form="savings-open"]'))return;
 if(field.closest('form[data-form^="product-"]')){
  productDraft.sourceAccountId=field.value;
  main.querySelectorAll('form[data-form="product-calculate"] [name="sourceAccountId"],form[data-form="product-join"] [name="sourceAccountId"]').forEach(select=>select.value=field.value);
 }
 const account=state.checking.accounts.find(a=>a.id===field.value);
 main.querySelectorAll('[data-funding-balance]').forEach(item=>item.textContent='선택한 계좌 출금 가능 잔액 '+won(account?.balance||0)+'.');
 invalidateSavingsFormApproval();
});
function invalidateSavingsFormApproval(){
 if(!pending||!['savings-open','chat-savings-open'].includes(pending.type))return;
 pending=undefined;main.querySelector('[data-action="savings-open-confirm"]')?.closest('section')?.remove();
}
document.addEventListener('input',event=>{
 if(event.target.name==='amount'&&event.target.closest('form[data-form="product-join"],form[data-form="savings-open"]'))invalidateSavingsFormApproval();
});


function billConnectionFields(data){return {alias:data.get('alias')||'',accountId:data.get('accountId'),automatic:data.has('automatic'),monthlyLimit:Number(data.get('monthlyLimit')),reason:data.get('reason')};}
function billConnectionInputs(c={}){return `<label>표시 이름 (선택)<input name="alias" maxlength="40" value="${esc(c.alias||'')}" placeholder="예: 우리 집 전기"></label><label>출금 계좌<select name="accountId">${checkingOptions(c.accountId)}</select></label><label class="check-label"><input type="checkbox" name="automatic" ${c.automatic?'checked':''}>새 청구서를 확인해 불러오면 자동 납부 예약</label><label>기관별 월 승인 한도 (원)<input name="monthlyLimit" type="number" min="1" max="100000000" step="1" required value="${c.monthlyLimit||100000}"></label><label>확인·변경 사유<input name="reason" maxlength="240" required placeholder="예: 매달 요금 납부용"></label>`;}
function billConnectionPreviewRows(p){const c=p.connection;return row('납부 기관',esc(c.billerName))+row('시연 고객번호',esc(c.customerNumberMasked))+row('표시 이름',esc(c.alias))+row('연결 상태',esc(c.status))+row('새 청구서 자동 예약',c.automatic?'켜짐':'꺼짐')+row('기관별 월 승인 한도',won(c.monthlyLimit))+row('확인 사유',esc(p.reason))+row('함께 취소할 미실행 자동 예약',p.cancelReservations.length+'건')+p.cancelReservations.map(b=>row(esc(b.reference),won(b.amount)+' · '+esc(b.scheduledDate))).join('')+`<p class="form-help">${esc(p.reservationNotice)}</p>`;}
function billCorrectionRows(b){
  const history=b.corrections?.length?`<details><summary>청구서 정정 이력</summary>${[...b.corrections].reverse().map(previous=>
    `<article class="bill-history">${row('정정 전 금액·납기일',won(previous.amount)+' · '+esc(previous.dueDate))}
    ${row('정정 사유',esc(previous.reason))}${row('정정 시각',date(previous.at))}
    ${btn('이전 청구서 원본 보기','everyday-bill-source:'+previous.sourceId)}</article>`).join('')}</details>`:'';
  if(!b.sourceId||!b.connectionId||b.status==='납부 완료')return history;
  return history+`<details><summary>청구서 정정</summary><form data-form="everyday-bill-correction" data-id="${esc(b.id)}" data-revision="${b.revision}">
    <p class="form-help">같은 기관·고객번호·청구월의 정정 내역 한 행이 담긴 CSV를 선택하세요.</p>
    ${btn('이 청구서의 정정 CSV 양식 받기','everyday-bill-correction-template:'+b.id)}
    <label>정정 청구서 CSV<input type="file" name="csv" accept=".csv,text/csv" required></label>
    <label>정정 사유<input name="reason" maxlength="240" required></label>
    <button>청구서 정정 미리보기</button></form></details>`;
}
function billReceiptCorrectionRows(summary,sourceId){
  if(!summary)return '';
  return row('정정 반영',summary.count+'회')+
    row('직전 청구 금액·납기일',won(summary.previousAmount)+' · '+esc(summary.previousDueDate))+
    row('적용된 납기일',esc(summary.appliedDueDate))+
    row('적용 원본 지문',`<code class="bill-code">${esc(sourceId)}</code>`)+
    row('직전 원본 지문',`<code class="bill-code">${esc(summary.previousSourceId)}</code>`)+
    btn('직전 청구서 원본 열기','everyday-bill-source:'+summary.previousSourceId);
}
function billProofRows(b){return (b.connectionId?row('청구월·시연 고객번호',esc(b.billingMonth)+' · '+esc(b.customerNumberMasked||'')):'')+(b.autoPayConsent?row('예약 당시 자동 납부 한도',won(b.autoPayConsent.monthlyLimit)):'')+(b.autoPayHoldReason&&b.status!=='납부 완료'?`<p class="form-help">${esc(b.autoPayHoldReason)}</p>`:'')+(b.sourceId?row('청구서 출처',esc(b.sourceFilename||'가상 기관 고지서'))+(b.sourceRow?row('원본 항목',b.sourceRow+'번째'+(b.sourceLineStart?' · CSV '+b.sourceLineStart+'~'+b.sourceLineEnd+'줄':'')):'')+btn('청구서 원본 보기','everyday-bill-source:'+b.sourceId):'<p class="form-help">기본 가상 예시 청구서</p>');}
function billConnectionsPage(preview,nav){
 const d=billConnectionsData;if(!d)return heading('납부 기관 연결')+nav;
 const connections=d.connections.map(c=>`<section data-connection-id="${esc(c.id)}"><div class="section-heading"><h2>${esc(c.alias)}</h2><span class="status-tag">${esc(c.status)}</span></div>${row('가상 기관',esc(c.billerName))}${row('시연 고객번호',esc(c.customerNumberMasked))}${row('연결 계좌',esc(checkingName(c.accountId)))}${row('새 청구서 자동 예약',c.automatic?'켜짐':'꺼짐')}${row('기관별 월 승인 한도',won(c.monthlyLimit))}${row('미실행 자동 예약',c.pendingAutomatic+'건')}${c.status==='연결 중'?`<div class="buttons">${btn('이번 달 연결 고지서 미리보기','everyday-bill-sync:'+c.id)}</div><details><summary>출금·자동 납부 조건 변경</summary><form data-form="everyday-bill-update" data-id="${esc(c.id)}" data-revision="${c.revision}">${billConnectionInputs(c)}<p class="form-help">자동 납부를 끄면 미실행 자동 예약을 취소합니다. 계좌/한도만 바꾸면 이미 승인한 예약은 당시 조건을 유지합니다.</p><button>기관 조건 변경 미리보기</button></form></details><details><summary>기관 연결 해지</summary><form data-form="everyday-bill-stop" data-id="${esc(c.id)}" data-revision="${c.revision}"><label>해지 사유<input name="reason" maxlength="240" required></label><p>미실행 자동 예약을 함께 취소합니다. 별도로 수동 승인한 예약과 납부 완료 기록은 유지합니다.</p><button>기관 연결 해지 미리보기</button></form></details>`:''}<details><summary>연결·동의 이력 ${c.history.length}건</summary>${c.history.map(e=>`<article class="bill-history">${row(esc(e.action),date(e.at))}${row('사유',esc(e.reason))}${row('당시 연결 계좌',esc(e.afterAccount?.name||checkingName(e.after.accountId)))}${row('자동 납부·한도',(e.after.automatic?'켜짐':'꺼짐')+' · '+won(e.after.monthlyLimit))}${row('취소한 자동 예약',e.cancelledBillIds.length+'건')}</article>`).join('')}</details></section>`).join('');
 return heading('납부 기관 연결')+nav+panel('내 청구서를 확인한 뒤 등록하세요',`<p>${esc(d.notice)}</p><p class="form-help">기관·고객번호·청구월당 한 건만 등록합니다. 한도 초과·납기 도래·잔액 부족은 다른 계좌로 대신 출금하지 않습니다. 실패한 회차는 새 수동 승인이 필요합니다.</p>`)+preview+
 `<div class="bill-connection-grid">${connections||'<section class="empty-state"><p>연결한 기관이 없습니다.</p><span>아래에서 가상 기관과 시연 고객번호를 등록해 주세요.</span></section>'}</div>`+
 `<div class="bill-connection-grid">${panel('가상 납부 기관 연결',`<form data-form="everyday-bill-open"><label>가상 기관<select name="billerId">${d.directory.map(b=>`<option value="${esc(b.id)}">${esc(b.name)} · ${esc(b.category)}</option>`).join('')}</select></label><label>시연 고객번호<input name="customerNumber" pattern="[A-Za-z0-9-]{3,32}" required maxlength="32" placeholder="DEMO-1001"></label>${billConnectionInputs()}<button>기관 연결 미리보기</button></form>`)}${panel('청구서 CSV 가져오기',`<p>내 연결 정보로 만든 CSV 예시를 받아 금액·납기일·메모를 편집할 수 있습니다. 실제 기관에서 받은 파일이 아니며, 확정 전에 새 청구서와 자동 예약 대상을 다시 확인합니다.</p>${btn('내 연결로 CSV 예시 받기','everyday-bill-template')}<form data-form="everyday-bill-csv"><label>청구서 CSV 파일 (UTF-8·64KB·30행 이내)<input name="csv" type="file" accept=".csv,text/csv" required></label><button>CSV 청구서 검토</button></form><p class="form-help">기관코드·고객번호·청구월·금액·납기일·메모 열을 사용합니다. 같은 청구월의 금액/납기일이 이미 등록한 값과 다르면 기존 청구서를 덮어쓰지 않습니다.</p>`)}</div>`+billSourceIndexRows(d.sources||[]);
}
function billSourcePage(nav){const r=billSource;let original;try{original=new TextDecoder('utf-8').decode(Uint8Array.from(atob(r.content),c=>c.charCodeAt(0)));}catch{original='원본 표시 형식을 확인해 주세요.';}return heading('청구서 원본')+nav+`<div class="buttons">${btn('납부 목록으로','page:납부')}${btn('원본 파일 저장','everyday-bill-download')}</div>`+panel('등록한 원본과 최초 처리 결과',row('파일 이름',esc(r.filename))+row('출처',r.kind==='csv'?'직접 가져온 CSV':'가상 기관의 합성 고지서')+row('파일 크기',r.bytes.toLocaleString()+'바이트')+row('원본 파일 지문',`<code class="bill-code">${esc(r.sourceId)}</code>`)+row('최초 등록 시각',date(r.at))+row('새 청구서 / 당시 중복',r.receipt.count+'건 / '+r.receipt.duplicateCount+'건')+row('당시 자동 예약',r.receipt.autoReserved+'건')+`<p class="form-help">서버에 보존한 원본 바이트의 지문입니다. 실제 기관 발급이나 수납을 증명하지는 않습니다. 줄바꿈·따옴표를 포함한 파일 원본을 그대로 저장할 수 있습니다.</p>`)+panel('이 원본과 연결된 청구서',r.receipt.rows.map(item=>`<article class="bill-history">${row(esc(item.reference),item.corrected?'청구서 정정':item.created?'최초 등록':'기존 청구서 · 중복 보존')}${btn('연결된 청구서 열기','everyday-bill-open-item:'+item.id)}</article>`).join(''))+panel('원본 내용',`<pre class="bill-source-content">${esc(original)}</pre>`);}
function downloadBillSource(source){const bytes=Uint8Array.from(atob(source.content),c=>c.charCodeAt(0)),url=URL.createObjectURL(new Blob([bytes],{type:source.kind==='demo-provider'?'application/json':'text/csv'})),link=document.createElement('a');link.href=url;link.download=source.filename;link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}
async function billConnectionAction(name,id){
 if(name==='everyday-bill-template'){const source=await api('bill-csv-template');downloadBillSource(source);return;}
 if(name==='everyday-bill-correction-template'){downloadBillSource(await api('bill-correction-template',{id}));return;}
 if(name==='everyday-bill-download'){downloadBillSource(billSource);return;}
 if(name==='everyday-bill-source'){billSource=await api('bill-source-read',{sourceId:id});page='청구서 원본';if(mobileView.matches)chatOpen=false;return renderProductDestination();}
 if(name==='everyday-bill-sync'){pending={type:'everyday',operation:'bill-sync-confirm',...await api('bill-sync-preview',{connectionIds:[id]})};render();main.querySelector('.everyday-preview')?.scrollIntoView({block:'center'});}
}


function alertAccountOptions(id){const account=state.checking.accounts.find(a=>a.id===(id||'DEMO-CHECKING'));return (account?.status==='해지 완료'?'<option value="" selected disabled>해지된 계좌 · 새 대상 계좌를 선택하세요</option>':'')+checkingOptions(id||'DEMO-CHECKING');}
function alertChangeRows(rule){return rule.changes?.length?`<details><summary>조건 변경 이력 ${rule.changes.length}건</summary>${[...rule.changes].reverse().map(item=>`<article class="history-entry">${row(esc(item.action||'조건 변경'),date(item.at))}${row('대상 계좌',esc(checkingName(item.after.accountId||item.before.accountId)))}${row('알림 상태',item.after.enabled===false?'중지':'사용')}${row('기준 금액',won(item.after.threshold??item.before.threshold))}</article>`).join('')}</details>`:'';}
function billSourceIndexRows(sources){return panel('청구서 원본 가져오기 이력',sources.length?`<div class="bill-source-index">${sources.map(source=>`<article class="bill-history" data-source-id="${esc(source.sourceId)}"><h3>${esc(source.filename)}</h3>${row('출처·등록 시각',(source.kind==='csv'?'CSV':'합성 고지서')+' · '+date(source.at))}${row('최초 새 청구서 / 중복',source.newCount+'건 / '+source.duplicateCount+'건')+(source.correctedCount?row('정정한 청구서',source.correctedCount+'건'):'')}${row('파일 크기',source.bytes.toLocaleString()+'바이트')}${row('원본 파일 지문',`<code class="bill-code">${esc(source.sourceId)}</code>`)}${btn('이 원본 열기','everyday-bill-source:'+source.sourceId)}</article>`).join('')}</div>`:'<p class="muted">확정해 가져온 원본이 없습니다. 다른 파일로 들어온 같은 청구서도 원본은 각각 보존하고 이 목록에서 열 수 있습니다.</p>');}

document.addEventListener('input',event=>{if(event.target.id==='menu-search'){menuQuery=event.target.value;updateMenuSearch();}});
document.addEventListener('keydown',event=>{if(event.target.id==='menu-search'&&event.key==='Escape'){event.preventDefault();menuQuery='';event.target.value='';updateMenuSearch();}});
