import React, {useEffect, useState} from 'react';
import {createRoot} from 'react-dom/client';
import {pages, mountDashboard} from './dashboard.js';
import './style.css';

function currentPage() {
  const id = location.hash.slice(1).split('/')[0];
  return Object.hasOwn(pages, id) ? id : 'summary';
}

function Dashboard({data}) {
  const [page, setPage] = useState(currentPage);
  useEffect(() => {
    const update = () => setPage(currentPage());
    window.addEventListener('hashchange', update);
    const cleanup = mountDashboard(data);
    return () => { cleanup(); window.removeEventListener('hashchange', update); };
  }, [data]);
  const date = new Intl.DateTimeFormat('id-ID', {dateStyle:'long', timeZone:'UTC'}).format(new Date(data.snapshot));
  return <>
    <aside className="sidebar"><div className="brand"><div className="brand-mark" aria-hidden="true"><i/><i/><i/></div>
      <div><strong>Asset Wellness</strong><span>UBP Bukittinggi</span></div></div>
      <nav aria-label="Halaman dashboard">{Object.entries(pages).map(([id,[label,,icon]]) =>
        <a key={id} href={'#'+id} aria-current={page===id?'page':undefined}><span aria-hidden="true" className="nav-icon">{icon}</span>{label}</a>)}</nav>
      <div className="source"><span>Sumber data</span><strong>CHECK DATA.xlsx</strong><small>Snapshot · {date}</small><button onClick={()=>location.reload()}>Keluar</button></div>
    </aside>
    <main><header className="page-header"><div><p className="eyebrow">Monitoring Asset Wellness</p><h1>{pages[page][0]}</h1><p>{pages[page][1]}</p></div><span className="org">UBP Bukittinggi</span></header>
    <div id="filters"/><p id="announcement" className="sr-only" aria-live="polite"/><div id="content"/></main>
  </>;
}

function App() {
  const [data, setData] = useState(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  async function login(event) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true); setError('');
    try {
      const credentials = btoa(form.get('user') + ':' + form.get('password'));
      const response = await fetch('/api/dashboard', {headers:{Authorization:'Basic '+credentials}, cache:'no-store'});
      if (!response.ok) throw new Error((await response.json()).detail || 'Gagal memuat dashboard.');
      const payload = await response.json();
      if (!payload.snapshot || !payload.history?.length) throw new Error('Snapshot tidak lengkap.');
      setData(payload);
    } catch (err) { setError(err.message); } finally { setBusy(false); }
  }
  if (data) return <Dashboard data={data}/>;
  return <main className="login"><form className="panel" onSubmit={login}><p className="eyebrow">UBP Bukittinggi</p><h1>Monitoring Asset Wellness</h1>
    <label>Nama pengguna<input name="user" autoComplete="username" required/></label>
    <label>Kata sandi<input name="password" type="password" autoComplete="current-password" required/></label>
    <button disabled={busy}>{busy?'Memuat…':'Masuk'}</button>{error && <p role="alert">{error}</p>}</form></main>;
}
createRoot(document.getElementById('root')).render(<App/>);
