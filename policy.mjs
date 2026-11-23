// Synthetic customer-facing documents. Internal support evidence stays separate.
const documents = [
  {
    id:'TRANSFER-04', title:'가상 이체 기본약관', article:'제4조', version:1, effective:'2020-01-01',
    until:'2026-01-01',
    terms:['이체','송금','출금','수취','입금'],
    text:'이체 내역은 출금과 은행의 처리 여부를 표시합니다. 받는 분의 확인 여부는 별도입니다.',
  },
  {
    id:'TRANSFER-04', title:'가상 이체 기본약관', article:'제4조', version:2, effective:'2026-01-01',
    terms:['이체','송금','출금','수취','입금','수령','받는 분'],
    text:'이체 확인증은 출금과 은행의 처리 상태를 증명합니다. 받는 분의 수취 확인을 증명하지 않습니다.',
  },
  {
    id:'RESERVE-02', title:'가상 예약 이체 안내', article:'제2조', version:1, effective:'2020-01-01',
    terms:['예약','잔액 부족','취소','실패','이체'],
    text:'예약 이체는 실행 시점에 잔액을 확인합니다. 잔액이 부족하면 실패하며 실행 전에는 취소할 수 있습니다.',
  },
  {
    id:'CARD-03', title:'가상 체크카드 이용 안내', article:'제3조', version:1, effective:'2020-01-01',
    terms:['카드','잠금','해제','승인'],
    text:'카드를 잠그거나 해제하려면 변경 후 상태를 확인하고 확정합니다.',
  },
];

const seoulDate = new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Seoul',year:'numeric',month:'2-digit',day:'2-digit'});

export function searchPolicies(query, at) {
  const asOf=seoulDate.format(new Date(at));
  const searchable=query.normalize('NFKC').replace(/\s+/g,' ');
  const ranked=documents
    .filter(doc=>doc.effective<=asOf && (!doc.until || doc.until>asOf))
    .map(doc=>({doc,score:doc.terms.reduce((score,term)=>score+(searchable.includes(term)?term.length:0),0)}))
    .filter(({score})=>score>0)
    .sort((a,b)=>b.score-a.score || a.doc.id.localeCompare(b.doc.id));
  return {
    asOf,
    matches:ranked.slice(0,3).map(({doc,score})=>({
      id:doc.id+'-v'+doc.version,title:doc.title,article:doc.article,
      version:doc.version,effective:doc.effective,text:doc.text,score,
    })),
  };
}
