/* Independent, synthetic browser demonstration. No original bank implementation or API. */
export const products=Object.freeze([
 {id:'month',name:'온결 한 달 쉼표',days:30,rate:2.3},
 {id:'quarter',name:'온결 차곡차곡',days:90,rate:2.8},
 {id:'year',name:'온결 든든한 해',days:365,rate:3.1}
].map(Object.freeze));
export const won=value=>new Intl.NumberFormat('ko-KR').format(value)+'원';
export function createState(){return {cash:3000000,living:850000,goal:0,deposit:0,version:0,sequence:0,pending:null,applied:{},receipts:[]};}
export const total=s=>s.cash+s.living+s.goal+s.deposit;
export const interest=(amount,product)=>Math.floor(amount*product.rate/100*product.days/365);
export function amountOf(text){
 const s=text.normalize('NFKC');
 const found=[...s.matchAll(/([+-]?\d[\d,]*(?:\.\d+)?)\s*(억|만|천)?\s*원/g)];
 if(!found.length)return null;if(found.length!==1)return NaN;
 const m=found[0];if(m[1].includes(',')&&!/^[+-]?\d{1,3}(?:,\d{3})+(?:\.\d+)?$/.test(m[1]))return NaN;
 const value=Number(m[1].replaceAll(',',''))*({'억':100000000,'만':10000,'천':1000}[m[2]]||1);
 return Number.isSafeInteger(value)&&value>0&&value<=100000000?value:NaN;
}
function makePreview(s,type,amount,extra={}){
 if(!Number.isSafeInteger(amount)||amount<=0)return {text:'금액을 양의 정수 원으로 알려 주세요. 예: 생활비 통장으로 5만원 옮겨줘.'};
 if(amount>s.cash)return {text:`온결 입출금의 가상 잔액 ${won(s.cash)}보다 큰 금액입니다. 더 작은 금액으로 다시 요청해 주세요.`};
 const p={id:'demo-'+(++s.sequence),revision:s.version,type,amount,...extra};s.pending=p;
 const title={move:'내 계좌 이동',goal:'여행 목표저축',deposit:'가상 예금 가입'}[type];
 return {text:'아직 가상 잔액은 바뀌지 않았습니다. 아래 조건을 확인한 뒤 직접 확정해 주세요.',preview:{...p,title},aiEligible:false};
}
export function respond(s,raw){
 const text=raw.normalize('NFKC').trim().slice(0,500), t=text.replace(/\s/g,'');
 s.pending=null;
 if(!text)return {text:'상품 비교나 가상 계좌 이동을 요청해 보세요.'};
 if(/비밀번호|주민|인증번호|실제계좌|실제송금/.test(t))return {text:'실제 계좌 정보나 인증 정보를 입력하지 마세요. 이 페이지는 합성 데이터만 사용하는 가상 시연입니다.'};
 if(/취소|중지|멈춰/.test(t))return {text:'대기 중이던 가상 거래 미리보기를 취소했습니다. 잔액은 바뀌지 않았습니다.'};
 const amount=amountOf(text);
 if(/생활비/.test(t)&&/옮|보내|이체|이동/.test(t))return makePreview(s,'move',amount);
 if(/목표|여행/.test(t)&&/모아|저축|넣|적립/.test(t))return makePreview(s,'goal',amount);
 if(/예금|쉼표|차곡차곡|든든한/.test(t)&&/가입|넣어|가입할/.test(t)){
  const p=/365|1년|일년|든든/.test(t)?products[2]:/30일|한달|쉼표/.test(t)?products[0]:products[1];
  return makePreview(s,'deposit',amount,{product:{...p},interest:Number.isSafeInteger(amount)?interest(amount,p):0});
 }
 if(/이체|송금|옮겨|출금|납부|대출|해지|발급|가입/.test(t))return {text:'이 공개 체험은 내 계좌 이동·여행 목표 모으기·가상 예금 가입만 지원합니다. 예: 생활비 통장으로 5만원 옮겨줘. 실제 돈은 이동하지 않습니다.'};
 if(/잔액|자산|내계좌|통장조회/.test(t))return {text:`가상 자산 합계는 ${won(total(s))}입니다.\n온결 입출금 ${won(s.cash)}\n생활비 통장 ${won(s.living)}\n여행 목표 ${won(s.goal)}\n예금 보관액 ${won(s.deposit)}`};
 if(/목표|여행/.test(t))return {text:`여행 목표에 ${won(s.goal)}를 모았습니다. '여행 목표에 10만원 모아줘'라고 요청하면 별도 확인 후 가상 잔액에서 옮깁니다.`};
 if(/예금|상품|금리|이자|추천|비교|개월|맡기|저축/.test(t)){
  if(Number.isNaN(amount))return {text:'예상 이자는 정수 원 금액으로 계산합니다. 예: 100만원 예금 상품 비교해줘.'};
  const base=amount||1000000;
  const facts=products.map(p=>`${p.name}: ${p.days}일, 연 ${p.rate.toFixed(2)}%, ${won(base)}의 기간 전체 예상 이자 ${won(interest(base,p))}`).join('\n');
  return {text:`공개 시연용 가상 상품을 비교해 드릴게요.\n${facts}\n\n기간이 달라 같은 기간의 수익 비교는 아닙니다. 단리·365일 기준이며 세금·수수료는 제외합니다.\n예: '온결 차곡차곡 예금에 100만원 가입해줘'.`,aiEligible:true,facts};
 }
 if(/안녕|처음|도움|뭐할|사용법|할수/.test(t))return {text:'안녕하세요, 온결 도우미입니다. 가상 상품을 비교하고, 내 계좌로 옮기거나 여행 목표에 모아볼 수 있어요. 왼쪽 예시를 누르거나 직접 질문해 보세요.',aiEligible:true};
 return {text:'이 체험에서는 예금 상품 비교, 가상 잔액 조회, 생활비 통장으로 이동, 여행 목표저축을 할 수 있습니다. 실제 AI 모드에서는 가상 상품과 프로젝트에 관한 설명도 물어볼 수 있습니다.',aiEligible:true};
}
export function confirm(s,id){
 if(Object.hasOwn(s.applied,id))return {...s.applied[id],duplicate:true};
 const p=s.pending;
 if(!p||p.id!==id||p.revision!==s.version)return {ok:false,text:'이 미리보기는 더 이상 사용할 수 없습니다. 요청을 다시 입력해 새로 확인해 주세요.'};
 if(p.amount>s.cash){s.pending=null;return {ok:false,text:'가상 출금 잔액이 부족합니다. 다시 요청해 주세요.'};}
 s.cash-=p.amount;
 if(p.type==='move')s.living+=p.amount;
 if(p.type==='goal')s.goal+=p.amount;
 if(p.type==='deposit')s.deposit+=p.amount;
 s.version++;s.pending=null;
 const destination={move:'생활비 통장',goal:'여행 목표',deposit:p.product?.name}[p.type];
 const result={ok:true,id,text:`가상 처리 완료: ${destination}에 ${won(p.amount)}을 반영했습니다. 실제 돈은 이동하지 않았습니다.`,amount:p.amount,type:p.type};
 s.applied[id]=result;s.receipts.push(result);
 if(s.receipts.length>200){const old=s.receipts.shift();delete s.applied[old.id];}
 return result;
}
export function cancel(s,id){if(s.pending?.id===id)s.pending=null;return {text:'가상 거래를 취소했습니다. 잔액은 바뀌지 않았습니다.'};}
export const aiFacts=s=>`프로젝트는 교육용 가상 은행입니다. 실제 거래는 없습니다. ${products.map(p=>`${p.name}는 ${p.days}일 연${p.rate}%`).join('. ')}. 현재 가상 자산합계 ${won(total(s))}. 가입/이체/목표저축은 규칙 시연의 별도 확인 버튼으로만 처리합니다.`;
