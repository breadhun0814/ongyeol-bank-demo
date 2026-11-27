import { useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import './style.css';

const roles = [
  {id:'personal', label:'개인 고객'},
  {id:'personal-2', label:'개인 고객 2'},
  {id:'business', label:'기업 담당자'},
  {id:'business-2', label:'기업 담당자 2'},
  {id:'staff', label:'은행 직원'},
  {id:'staff-2', label:'은행 직원 2'},
  {id:'admin', label:'관리자'},
];

function BankApp() {
  const [startupError, setStartupError] = useState(false);
  useEffect(() => {
    import('./app.js').catch(() => setStartupError(true));
  }, []);
  return <>
    <header className="site-header"><div className="header-inner">
      <div className="brand"><span className="brand-mark" aria-hidden="true"><i></i><i></i></span><strong>온결은행</strong></div>
      <span className="badge">시연용</span>
      <nav id="topnav" className="topnav" aria-label="뱅킹 서비스"></nav>
      <label className="role">
        <span>시연 계정 </span>
        <select id="role">{roles.map(role => <option key={role.id} value={role.id}>{role.label}</option>)}</select>
      </label>
    </div></header>
    <div className="layout"><main id="main"></main><aside id="chat"></aside></div>
    <footer className="site-footer"><strong>온결은행</strong><a href="/portfolio">프로젝트 포트폴리오</a><button type="button" data-action="logout">세션 종료</button><span>ONGYEOL BANK</span></footer>
    <div id="chat-backdrop" hidden data-action="chat-close"></div>
    <div id="notice" role="status">{startupError && '앱을 불러올 수 없습니다. 새로고침해 주세요.'}</div>
    <nav id="nav" aria-label="은행 메뉴"></nav>
  </>;
}

createRoot(document.getElementById('root')!).render(<BankApp />);
