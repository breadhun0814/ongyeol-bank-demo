import { searchPolicies } from './policy.mjs';

const cases = [
  {query:'출금이 성공하면 수취 확인도 된 건가요?',at:'2026-11-23T12:00:00Z',expected:'TRANSFER-04-v2'},
  {query:'예전 송금의 수취 확인 규정',at:'2025-04-01T00:00:00Z',expected:'TRANSFER-04-v1'},
  {query:'예약 건을 취소하고 싶어요',at:'2026-11-23T12:00:00Z',expected:'RESERVE-02-v1'},
  {query:'체크카드 잠금 해제 시 승인',at:'2026-11-23T12:00:00Z',expected:'CARD-03-v1'},
  {query:'지정일에 돈이 모자라면 어떻게 되나요?',at:'2026-11-23T12:00:00Z',expected:'RESERVE-02-v1'},
  {query:'주택담보 관련 약관',at:'2026-11-23T12:00:00Z',expected:null},
];
const results=cases.map(test=>{
  const found=searchPolicies(test.query,test.at).matches.map(doc=>doc.id);
  return {...test,found,pass:test.expected===null?found.length===0:found.includes(test.expected)};
});
const relevant=results.filter(test=>test.expected!==null);
console.log(JSON.stringify({
  method:'키워드 검색 · 소규모 합성 사례',
  recallAt3:relevant.filter(test=>test.pass).length/relevant.length,
  relevantCases:relevant.length,
  noMatchCases:results.filter(test=>test.expected===null),
  failures:relevant.filter(test=>!test.pass),
},null,2));
