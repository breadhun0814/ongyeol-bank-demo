// Shared synthetic customer documents for Python and JavaScript checks.
import documents from './policy-data.json' with {type:'json'};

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
