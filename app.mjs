import {createState,respond,confirm,cancel,total,won,aiFacts} from './demo-core.mjs';
import * as ai from './ai-client.mjs';
const $=s=>document.querySelector(s);
const node=(tag,text,cls)=>{const el=document.createElement(tag);if(text!==undefined)el.textContent=text;if(cls)el.className=cls;return el;};
let state=createState(),mode='rules',busy=false,loading=false,generation=0,loadId=0,compatible=false,interrupted=false,activeMessage=null;
const log=$('#chat-log'),input=$('#chat-input'),form=$('#chat-form');
function updateWallet(){
 $('#total-assets').textContent=won(total(state));$('#deposit-value').textContent=won(state.deposit);$('#goal-value').textContent=won(state.goal);
 $('#account-summary').replaceChildren(...[['온결 입출금',state.cash],['생활비 통장',state.living]].map(([label,value])=>{const row=node('div');row.append(node('span',label),node('b',won(value)));return row;}));
}
function updateMode(){
 $('#mode-badge').textContent=mode==='ai'?'실제 브라우저 AI · 실험용':loading?'모델 준비 중 · 기본 규칙 시연':'규칙 기반 시연';
 $('#open-ai').textContent=mode==='ai'?'AI 설정':loading?'AI 준비 상태':'실제 AI 사용 · 선택';
 $('#load-ai').disabled=!compatible||!$('#ai-consent').checked||loading||mode==='ai';
 $('#cancel-load').hidden=!loading;$('#clear-model').disabled=loading||busy;
}
function setBusy(value){busy=value;$('#send-message').disabled=value;$('#stop-answer').hidden=!value;document.querySelectorAll('[data-question]').forEach(b=>b.disabled=value);updateMode();}
function scrollChat(){log.scrollTop=log.scrollHeight;}
function message(text,role='assistant',label='rules'){
 const item=node('div',undefined,'message '+role),meta=node('small',role==='user'?'나':label==='ai'?'온결 · 실제 브라우저 AI':label==='fallback'?'온결 · 규칙 대체':'온결 · 규칙 시연');
 const body=node('div',text,'message-body');item.append(meta,body);log.append(item);
 while(log.children.length>70)log.firstElementChild.remove();scrollChat();return {item,body,meta};
}
function invalidatePreviews(reason){
 document.querySelectorAll('.confirmation:not([data-done])').forEach(card=>{card.dataset.done='true';card.querySelectorAll('button').forEach(b=>b.disabled=true);card.querySelector('.confirmation-note').textContent=reason;});
}
function previewCard(parent,p){
 const card=node('div',undefined,'confirmation');card.append(node('h4',p.title+' 미리보기'));const dl=node('dl');
 const rows=[['출금','온결 입출금'],['금액',won(p.amount)],['대상',p.type==='move'?'생활비 통장':p.type==='goal'?'여행 목표':p.product.name]];
 if(p.product)rows.push(['기간·연 금리',`${p.product.days}일 · ${p.product.rate.toFixed(2)}%`],['예상 이자',won(p.interest)]);
 for(const [a,b] of rows){const row=node('div');row.append(node('dt',a),node('dd',b));dl.append(row);}card.append(dl);
 const actions=node('div',undefined,'actions'),accept=node('button','가상 거래 확정','button primary'),reject=node('button','취소','button');
 accept.type=reject.type='button';actions.append(accept,reject);card.append(actions,node('p','실제 돈은 이동하지 않습니다. 확정 전에는 가상 잔액도 바뀌지 않습니다.','confirmation-note'));
 accept.addEventListener('click',()=>{if(card.dataset.done)return;const r=confirm(state,p.id);card.dataset.done='true';accept.disabled=reject.disabled=true;card.querySelector('.confirmation-note').textContent=r.ok?'가상 처리를 완료했습니다.':'새 미리보기가 필요합니다.';message(r.text);updateWallet();});
 reject.addEventListener('click',()=>{if(card.dataset.done)return;cancel(state,p.id);card.dataset.done='true';accept.disabled=reject.disabled=true;card.querySelector('.confirmation-note').textContent='취소됨 · 잔액 변경 없음';message('가상 거래를 취소했습니다. 잔액은 바뀌지 않았습니다.');});
 parent.item.append(card);scrollChat();
}
function welcome(){message('안녕하세요, 온결 도우미입니다.\n가상 상품을 비교하거나 생활비 통장으로 옮기고, 여행 목표에 모아보세요. 거래는 미리보기를 확인한 뒤 직접 확정합니다.\n기본 답변은 규칙 기반입니다. 원하는 경우에만 ‘실제 AI 사용’을 선택하세요.');}
async function send(text){
 if(busy||!text.trim())return;const question=text.trim().slice(0,500);input.value='';invalidatePreviews('새 질문으로 이전 미리보기가 종료됐습니다.');message(question,'user');
 const result=respond(state,question);
 if(mode!=='ai'||!result.aiEligible){const m=message(result.text);if(result.preview)previewCard(m,result.preview);return;}
 if(result.facts)message('가상 상품 조건 · 시연 계산\n'+result.facts+'\n기간이 서로 다르며 단리·365일 기준, 세금·수수료는 제외한 예시입니다.');
 setBusy(true);interrupted=false;const id=++generation;const m=message('답변을 준비하고 있습니다…','assistant','ai');activeMessage=m;$('#chat-status').textContent='내 기기의 AI가 설명을 준비하고 있습니다.';
 let timer;
 try{
  await Promise.race([ai.answer(question,aiFacts(state)+(result.facts?'\n'+result.facts:''),value=>{if(id===generation){m.body.textContent=value;scrollChat();}},Boolean(result.facts)),new Promise((_,reject)=>{timer=setTimeout(()=>{if(id===generation)ai.stop();reject(new Error('AI 응답 시간 초과'));},45000);})]);
  if(id===generation&&interrupted)m.meta.textContent='온결 · 실제 AI 응답 중지됨';
 }catch{
  if(id===generation){ai.stop();mode='rules';m.meta.textContent='온결 · 규칙 대체';m.body.textContent='실제 AI 응답을 완료하지 못해 규칙 기반 안내로 전환했습니다.\n\n'+result.text;$('#ai-status').textContent='AI를 중지했습니다. 기본 시연을 계속 사용할 수 있습니다.';}
 }finally{clearTimeout(timer);if(id===generation){activeMessage=null;$('#chat-status').textContent='';setBusy(false);input.focus();}}
}
form.addEventListener('submit',event=>{event.preventDefault();send(input.value);});
input.addEventListener('keydown',event=>{if(event.key==='Enter'&&!event.shiftKey&&!event.isComposing){event.preventDefault();if(input.value.trim())form.requestSubmit();}});
input.addEventListener('input',()=>{if(state.pending){state.pending=null;invalidatePreviews('입력 내용이 바뀌어 미리보기를 종료했습니다. 다시 요청해 주세요.');}});
document.querySelectorAll('[data-question]').forEach(b=>b.addEventListener('click',()=>send(b.dataset.question)));
document.querySelectorAll('[data-example]').forEach(a=>a.addEventListener('click',()=>{send(a.dataset.example);setTimeout(()=>input.focus({preventScroll:true}),100);}));
$('#stop-answer').addEventListener('click',()=>{interrupted=true;ai.interrupt();$('#chat-status').textContent='AI 응답 중지를 요청했습니다.';});
$('#reset-demo').addEventListener('click',()=>{generation++;if(busy){ai.stop();mode='rules';}interrupted=false;setBusy(false);state=createState();log.replaceChildren();$('#chat-status').textContent='';updateWallet();welcome();input.focus({preventScroll:true});});

const aiDialog=$('#ai-dialog');
$('#open-ai').addEventListener('click',async()=>{aiDialog.showModal();$('#gpu-status').textContent='브라우저의 GPU 호환성을 확인하고 있습니다.';const c=await ai.compatibility();compatible=c.ok;$('#gpu-status').textContent=c.text;updateMode();});
$('#ai-consent').addEventListener('change',updateMode);
$('#load-ai').addEventListener('click',async()=>{
 if(loading||!compatible||!$('#ai-consent').checked||mode==='ai')return;
 const id=++loadId;loading=true;$('#ai-progress').hidden=false;$('#ai-progress').value=0;$('#ai-status').textContent='모델을 준비합니다. 네트워크와 기기에 따라 몇 분이 걸릴 수 있습니다.';updateMode();let timer;
 try{
  await Promise.race([ai.load(value=>{if(id===loadId){$('#ai-progress').value=value;$('#ai-status').textContent=`모델 준비 중 ${Math.round(value*100)}% · 기본 시연은 계속 사용할 수 있습니다.`;}}),new Promise((_,reject)=>{timer=setTimeout(()=>{if(id===loadId)ai.stop();reject(new Error('model preparation timeout'));},180000);})]);
  if(id!==loadId)return;mode='ai';$('#ai-progress').value=1;$('#ai-status').textContent='실제 AI가 준비됐습니다. 이 기기에서 가상 상품과 프로젝트를 설명합니다. 거래는 별도 확인을 따릅니다.';
 }catch{if(id===loadId){mode='rules';ai.stop();$('#ai-status').textContent='모델을 준비하지 못했습니다. 네트워크·GPU·저장 공간을 확인하거나 기본 시연을 계속 사용하세요. 일부 파일은 캐시에 남아 있을 수 있습니다.';}}
 finally{clearTimeout(timer);if(id===loadId){loading=false;updateMode();}}
});
function useRules(){loadId++;loading=false;mode='rules';generation++;ai.stop();if(activeMessage){activeMessage.meta.textContent='온결 · 실제 AI 응답 중지됨';if(activeMessage.body.textContent==='답변을 준비하고 있습니다…')activeMessage.body.textContent='AI 응답을 중지했습니다. 기본 시연을 계속 사용할 수 있습니다.';activeMessage=null;}setBusy(false);$('#ai-progress').hidden=true;$('#chat-status').textContent='';$('#ai-status').textContent='기본 규칙 시연을 사용합니다. 이미 받은 모델은 캐시에 남을 수 있습니다.';updateMode();}
$('#cancel-load').addEventListener('click',useRules);$('#use-rules').addEventListener('click',()=>{useRules();aiDialog.close();});
$('#clear-model').addEventListener('click',async()=>{if(loading||busy)return;useRules();$('#clear-model').disabled=true;$('#ai-status').textContent='이 모델의 캐시를 삭제하고 있습니다.';try{await ai.clearCache();$('#ai-status').textContent='이 체험 모델의 캐시를 삭제했습니다. 다음 실제 AI 사용 시 다시 내려받습니다.';}catch{$('#ai-status').textContent='캐시 삭제를 완료하지 못했습니다. 브라우저의 사이트 저장 공간 설정에서도 관리할 수 있습니다.';}finally{updateMode();}});

document.querySelectorAll('[data-close-dialog]').forEach(b=>b.addEventListener('click',()=>b.closest('dialog').close()));
document.querySelectorAll('[data-image]').forEach(b=>b.addEventListener('click',()=>{$('#large-image').src=b.dataset.image;$('#large-image').alt=b.dataset.caption;$('#image-caption').textContent=b.dataset.caption;$('#image-dialog').showModal();}));
const menu=$('#main-nav'),toggle=$('.menu-toggle');toggle.addEventListener('click',()=>{const open=menu.classList.toggle('open');toggle.setAttribute('aria-expanded',String(open));});
menu.querySelectorAll('a').forEach(a=>a.addEventListener('click',()=>{menu.classList.remove('open');toggle.setAttribute('aria-expanded','false');}));
document.addEventListener('keydown',e=>{if(e.key==='Escape'){menu.classList.remove('open');toggle.setAttribute('aria-expanded','false');}});
document.querySelectorAll('[data-route]').forEach(button=>button.addEventListener('click',()=>{
 document.querySelectorAll('[data-route]').forEach(b=>{const chosen=b===button;b.classList.toggle('active',chosen);b.setAttribute('aria-pressed',String(chosen));});
 const actual=button.dataset.route==='ai';const rows=actual?[['방문자 브라우저','WebGPU를 지원하는 환경'],['사용자가 선택한 모델 받기','공개 배포처에서 모델과 실행 파일 수신'],['기기 안에서 AI 설명 생성','거래는 규칙 미리보기에서 별도로 확인']]:[['방문자 브라우저','질문과 가상 계좌'],['규칙 기반 해석','가상 상품 조회 · 미리보기 생성'],['사용자 별도 확인','이 탭의 예시 잔액만 변경']];
 const parts=[];rows.forEach(([title,detail],i)=>{if(i)parts.push(node('i','│'));const box=node('div',title);box.append(node('span',detail));parts.push(box);});$('#route-visual').replaceChildren(...parts);
 $('#route-description').textContent=actual?'사용자가 동의한 경우에만 모델을 내려받습니다. 대화는 방문자 기기에서 처리하며, 실제 AI도 잔액을 직접 바꾸지 않습니다.':'기본 체험은 모델이나 API를 호출하지 않습니다. 정해진 규칙으로 상품과 가상 거래 흐름을 설명합니다.';
}));
updateWallet();welcome();updateMode();

// Presentation-only enhancement. Content stays visible if motion is unavailable.
function setupScrollMotion(){
 if(typeof window.matchMedia!=='function')return;
 const preference=window.matchMedia('(prefers-reduced-motion: reduce)');
 const targets=[...document.querySelectorAll('.section-heading > div:first-child, .section-heading > p, .story-grid > div:first-child, .story-body > p, .journey > div, .feature, .screen-card, .architecture-grid > div, .tech-list > div, .validation-grid > div:first-child, .scope-cards > article, .closing > .eyebrow, .closing > h2, .closing > .actions')];
 let observer=null;
 const reveal=element=>{element.classList.add('is-revealed');observer?.unobserve(element);};
 const showAll=()=>{observer?.disconnect();observer=null;targets.forEach(element=>{element.classList.remove('scroll-reveal');element.classList.add('is-revealed');element.style.removeProperty('--reveal-delay');});};
 if(preference.matches||!('IntersectionObserver' in window))return;
 try{
  observer=new IntersectionObserver(entries=>{for(const entry of entries)if(entry.isIntersecting)reveal(entry.target);},{threshold:0.08,rootMargin:'0px 0px -32px 0px'});
  const groups=new Map();
  for(const element of targets){
   const bounds=element.getBoundingClientRect();
   if(bounds.top<window.innerHeight-32){reveal(element);continue;}
   const order=groups.get(element.parentElement)||0;groups.set(element.parentElement,order+1);
   element.style.setProperty('--reveal-delay',Math.min(order,2)*70+'ms');
   element.classList.add('scroll-reveal');observer.observe(element);
  }
 }catch{showAll();return;}
 // Keyboard focus must never land on an invisible action.
 document.addEventListener('focusin',event=>{
  const element=event.target.closest?.('.scroll-reveal');
  if(element){element.classList.add('reveal-immediate');reveal(element);}
 });
 const onPreferenceChange=event=>{if(event.matches)showAll();};
 if(preference.addEventListener)preference.addEventListener('change',onPreferenceChange);
 else preference.addListener?.(onPreferenceChange);
 window.addEventListener('pageshow',event=>{if(event.persisted)showAll();});
}
setupScrollMotion();
