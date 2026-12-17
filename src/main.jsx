import React, {useCallback, useEffect, useState} from 'react';
import {createRoot} from 'react-dom/client';
import {pages, mountDashboard} from './dashboard.js';
import {ApiError, download, request} from './api.js';
import {adminPages, AdminPage} from './admin.jsx';
import './style.css';

const roleLabels = {admin: 'Admin', uploader: 'Uploader', viewer: 'Viewer'};

function allowedAdminPages(user) {
  return Object.entries(adminPages).filter(([, page]) => page.roles.includes(user.role));
}

function currentPage(user) {
  const id = location.hash.slice(1).split('/')[0];
  if (Object.hasOwn(pages, id)) return id;
  if (Object.hasOwn(adminPages, id) && adminPages[id].roles.includes(user.role)) return id;
  return 'summary';
}

function DashboardView({data, hidden, canConfirm}) {
  useEffect(() => mountDashboard(data, {external: Object.keys(adminPages), canConfirm}), [data, canConfirm]);
  return <div hidden={hidden}><div id="filters"/><p id="announcement" className="sr-only" aria-live="polite"/><div id="content"/></div>;
}

function Shell({user, onLogout, onExpired}) {
  const [page, setPage] = useState(() => currentPage(user));
  const [data, setData] = useState(null);
  const [dataError, setDataError] = useState('');
  const [exportStatus, setExportStatus] = useState('');

  const loadData = useCallback(async () => {
    try {
      const payload = await request('/api/dashboard');
      if (!payload.snapshot || !payload.history?.length) throw new Error('Snapshot tidak lengkap.');
      setData(payload);
      setDataError('');
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) return onExpired();
      setDataError(err.message);
    }
  }, [onExpired]);

  useEffect(() => { loadData(); }, [loadData]);
  useEffect(() => {
    const update = () => setPage(currentPage(user));
    window.addEventListener('hashchange', update);
    return () => window.removeEventListener('hashchange', update);
  }, [user]);

  async function exportSnapshot() {
    setExportStatus('Menyiapkan file…');
    try {
      await download(`/api/snapshots/${data.snapshot}/export`);
      setExportStatus('');
    } catch (err) {
      setExportStatus('Ekspor gagal: ' + err.message);
    }
  }

  const admin = Object.hasOwn(adminPages, page) ? adminPages[page] : null;
  const [title, description] = admin ? [admin.label, admin.description] : pages[page];
  const date = data && new Intl.DateTimeFormat('id-ID', {dateStyle: 'long', timeZone: 'UTC'}).format(new Date(data.snapshot));
  const link = (id, label, icon) => <a key={id} href={'#' + id} aria-current={page === id ? 'page' : undefined}>
    <span aria-hidden="true" className="nav-icon">{icon}</span>{label}</a>;
  const extra = allowedAdminPages(user);

  return <>
    <aside className="sidebar"><div className="brand"><div className="brand-mark" aria-hidden="true"><i/><i/><i/></div>
      <div><strong>Asset Wellness</strong><span>UBP Bukittinggi</span></div></div>
      <nav aria-label="Halaman dashboard">{Object.entries(pages).map(([id, [label, , icon]]) => link(id, label, icon))}</nav>
      {extra.length > 0 && <nav aria-label="Administrasi" className="nav-admin">{extra.map(([id, p]) => link(id, p.label, p.icon))}</nav>}
      <div className="source">
        <span>Data terakhir</span><strong>{date || 'Belum ada data'}</strong>
        {data && <button onClick={exportSnapshot}>Ekspor snapshot (Excel)</button>}
        {exportStatus && <small role="status">{exportStatus}</small>}
        <span className="signed-in">{user.fullName || user.username} · {roleLabels[user.role]}</span>
        <button onClick={onLogout}>Keluar</button>
      </div>
    </aside>
    <main><header className="page-header"><div><p className="eyebrow">Monitoring Asset Wellness</p><h1>{title}</h1><p>{description}</p></div><span className="org">UBP Bukittinggi</span></header>
      {admin && <AdminPage id={page} user={user} onExpired={onExpired} onUploaded={loadData}/>}
      {data ? <DashboardView data={data} hidden={Boolean(admin)} canConfirm={user.role !== 'viewer'}/>
        : !admin && <p className="empty">{dataError || 'Memuat dashboard…'}</p>}
    </main>
  </>;
}

function Login({onLogin}) {
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  async function submit(event) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true); setError('');
    try {
      onLogin(await request('/api/auth/login', {method: 'POST', body: {username: form.get('user'), password: form.get('password')}}));
    } catch (err) { setError(err.message); } finally { setBusy(false); }
  }
  return <main className="login"><form className="panel" onSubmit={submit}><p className="eyebrow">UBP Bukittinggi</p><h1>Monitoring Asset Wellness</h1>
    <label>Nama pengguna<input name="user" autoComplete="username" required/></label>
    <label>Kata sandi<input name="password" type="password" autoComplete="current-password" required/></label>
    <button disabled={busy}>{busy ? 'Memuat…' : 'Masuk'}</button>{error && <p role="alert">{error}</p>}</form></main>;
}

function App() {
  const [user, setUser] = useState(undefined);
  useEffect(() => { request('/api/auth/me').then(setUser, () => setUser(null)); }, []);
  const expired = useCallback(() => setUser(null), []);
  async function logout() {
    try { await request('/api/auth/logout', {method: 'POST'}); } finally {
      // Reload to drop the dashboard data and module state from memory.
      location.hash = '';
      location.reload();
    }
  }
  if (user === undefined) return null;
  if (!user) return <Login onLogin={setUser}/>;
  return <Shell key={user.id} user={user} onLogout={logout} onExpired={expired}/>;
}

createRoot(document.getElementById('root')).render(<App/>);
