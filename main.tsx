import { useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import './style.css';

const roles = [
  {id:'personal', label:'개인 고객'},
  {id:'business', label:'기업 담당자'},
  {id:'staff', label:'은행 직원'},
  {id:'admin', label:'관리자'},
];

function BankApp() {
  const [startupError, setStartupError] = useState(false);
  useEffect(() => {
    import('./app.js').catch(() => setStartupError(true));
  }, []);
  return <>
    <header>
      <strong className="brand">◈ 온결은행</strong>
      <span className="badge">가상 은행 · 시연용</span>
      <label className="role">
        <span>시연 계정 </span>
        <select id="role">{roles.map(role => <option key={role.id} value={role.id}>{role.label}</option>)}</select>
      </label>
    </header>
    <div className="layout"><main id="main"></main><aside id="chat"></aside></div>
    <div id="notice" role="status">{startupError && '앱을 불러올 수 없습니다. 새로고침해 주세요.'}</div>
    <nav id="nav" aria-label="은행 메뉴"></nav>
  </>;
}

createRoot(document.getElementById('root')!).render(<BankApp />);
