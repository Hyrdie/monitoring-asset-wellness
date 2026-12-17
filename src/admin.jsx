import React, {useCallback, useEffect, useState} from 'react';
import {ApiError, download, request, sendFile} from './api.js';

export const adminPages = {
  uploads: {label: 'Unggah Data', icon: '⇪', roles: ['admin', 'uploader'],
    description: 'Unggah workbook Database for Dashboard Asset Wellness. Snapshot baru langsung tampil di dashboard.'},
  users: {label: 'Pengguna', icon: '☺', roles: ['admin'], description: 'Kelola akun, peran, dan akses pengguna.'},
  audit: {label: 'Log Audit', icon: '☰', roles: ['admin'], description: 'Catatan seluruh aktivitas pengguna.'},
};

const PAGE_SIZE = 50;
const megabytes = bytes => (bytes / 1024 / 1024).toLocaleString('id-ID', {maximumFractionDigits: 1}) + ' MB';
const roles = [['admin', 'Admin'], ['uploader', 'Uploader'], ['viewer', 'Viewer']];
const dateTime = new Intl.DateTimeFormat('id-ID', {dateStyle: 'medium', timeStyle: 'short', timeZone: 'Asia/Jakarta'});
const dateOnly = new Intl.DateTimeFormat('id-ID', {dateStyle: 'medium', timeZone: 'UTC'});
const when = value => value ? dateTime.format(new Date(value)) : '—';
const day = value => value ? dateOnly.format(new Date(value + 'T00:00Z')) : '—';
const bytes = value => value >= 1048576 ? (value / 1048576).toFixed(1) + ' MB' : Math.ceil(value / 1024) + ' KB';
const today = () => new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10);

const actionLabels = {
  'auth.login': 'Masuk', 'auth.login_failed': 'Gagal masuk', 'auth.logout': 'Keluar',
  'dashboard.view': 'Membuka dashboard', 'table.export': 'Ekspor tabel', 'snapshot.export': 'Ekspor snapshot',
  'upload.succeeded': 'Unggah berhasil', 'upload.failed': 'Unggah gagal', 'upload.list': 'Melihat riwayat unggahan',
  'upload.download': 'Mengunduh file unggahan', 'user.list': 'Melihat daftar pengguna', 'user.create': 'Membuat pengguna',
  'user.update': 'Mengubah pengguna', 'audit.view': 'Melihat log audit',
};

function useApi(onExpired) {
  return useCallback(async (call, setError) => {
    try {
      setError('');
      return await call();
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) onExpired();
      else setError(err.message);
      return undefined;
    }
  }, [onExpired]);
}

function Pager({offset, total, onChange}) {
  if (total <= PAGE_SIZE) return <div className="pager"><small>{total} entri</small></div>;
  return <div className="pager"><small>{offset + 1}–{Math.min(offset + PAGE_SIZE, total)} dari {total}</small>
    <button disabled={offset === 0} onClick={() => onChange(offset - PAGE_SIZE)}>Sebelumnya</button>
    <button disabled={offset + PAGE_SIZE >= total} onClick={() => onChange(offset + PAGE_SIZE)}>Berikutnya</button></div>;
}

// A List of Assets on its own (MAXIMO export) keeps the unit sheets and WOs of an earlier snapshot.
const summaryText = summary => summary.source === 'assets'
  ? `Pembaruan List of Assets: ${summary.maximo} aset master · data unit & WO dari snapshot ${day(summary.baseSnapshotDate)}`
  : `${summary.unitRows} aset unit · ${summary.maximo} aset master · ${summary.wo ?? 0} WO`;

const statusPill = {succeeded: ['green', 'Berhasil'], failed: ['red', 'Gagal'], processing: ['yellow', 'Diproses']};

function Uploads({onExpired, onUploaded}) {
  const call = useApi(onExpired);
  const [list, setList] = useState({items: [], total: 0});
  const [offset, setOffset] = useState(0);
  const [error, setError] = useState('');
  const [formError, setFormError] = useState('');
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState('');
  const maxMb = list?.maxUploadMb;

  const load = useCallback(() => call(() => request(`/api/uploads?limit=${PAGE_SIZE}&offset=${offset}`), setError)
    .then(result => result && setList(result)), [call, offset]);
  useEffect(() => { load(); }, [load]);

  async function submit(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const file = form.elements.file.files[0];
    if (!/\.xlsx?$/i.test(file.name)) return setFormError('File harus berformat .xlsx atau .xls.');
    if (maxMb && file.size > maxMb * 1024 * 1024) {
      return setFormError(`Ukuran file ${megabytes(file.size)} melebihi batas ${maxMb} MB.`);
    }
    setBusy(true); setMessage(''); setFormError('');
    const result = await call(async () => {
      setProgress('Menyiapkan unggahan…');
      const {upload, uploadUrl} = await request('/api/uploads', {method: 'POST', body: {
        filename: file.name, sizeBytes: file.size, contentType: file.type, snapshotDate: form.elements.snapshot_date.value}});
      try {
        await sendFile(uploadUrl, file, share => setProgress(`Mengirim file… ${Math.round(share * 100)}%`));
      } catch (err) {
        await request(`/api/uploads/${upload.id}/abort`, {method: 'POST', body: {error: err.message}}).catch(() => {});
        throw err;
      }
      setProgress('Memproses workbook…');
      return request(`/api/uploads/${upload.id}/complete`, {method: 'POST'});
    }, setFormError);
    setBusy(false); setProgress('');
    if (result) {
      setMessage(`Snapshot ${day(result.snapshotDate)} tersimpan. ${summaryText(result.summary)}.`);
      form.reset();
      onUploaded();
    }
    setOffset(0);
    load();
  }

  const fileAction = (label, path) => <button onClick={() => call(() => download(path), setError)}>{label}</button>;
  const originalFile = id => <button onClick={() => call(async () => {
    const link = document.createElement('a');
    link.href = (await request(`/api/uploads/${id}/file`)).url;
    link.click();
  }, setError)}>Unduh file</button>;
  return <>
    <section className="panel"><div className="panel-head"><div><h2>Unggah workbook</h2>
      <p>Dua jenis file bisa diunggah di sini:</p>
      <ul className="upload-kinds">
        <li><strong>Workbook Database for Dashboard Asset Wellness</strong> (sheet BB, BS, BM, List of Assets, dan List of Work Orders): memperbarui semua data.</li>
        <li><strong>Ekspor List of Assets dari MAXIMO</strong> (satu sheet), misalnya setelah Meeting Engineering Judgement: memperbarui status wellness dan data MAXIMO. Data unit dan WO memakai snapshot terakhir sebelum tanggal yang dipilih.</li>
      </ul>
      <p>File .xlsx atau .xls{maxMb ? `, maksimal ${maxMb} MB` : ''}. Mengunggah tanggal yang sudah ada akan menggantikan snapshot tersebut.</p></div></div>
      <form className="admin-form" onSubmit={submit}>
        <label className="control">File workbook (.xlsx/.xls{maxMb ? `, maks. ${maxMb} MB` : ''})<input type="file" name="file" accept=".xlsx,.xls" required/></label>
        <label className="control">Tanggal snapshot<input type="date" name="snapshot_date" defaultValue={today()} max={today()} required/></label>
        <button className="primary" disabled={busy}>{busy ? 'Memproses…' : 'Unggah'}</button>
      </form>
      {progress && <p role="status">{progress}</p>}
      {formError && <p className="form-error" role="alert">{formError}</p>}
      {message && <p className="form-success" role="status">{message}</p>}
    </section>
    <section className="panel"><div className="panel-head"><div><h2>Riwayat Unggahan</h2>
      <p>Snapshot aktif adalah unggahan terakhir yang berhasil untuk setiap tanggal.</p></div></div>
      {error && <p className="form-error" role="alert">{error}</p>}
      <div className="table-wrap"><table><thead><tr>
        {['Waktu unggah', 'Oleh', 'File', 'Tanggal snapshot', 'Status', 'Keterangan', 'Aksi'].map(h => <th key={h} scope="col">{h}</th>)}
      </tr></thead><tbody>{list.items.map(upload => <tr key={upload.id}>
        <td>{when(upload.createdAt)}</td><td>{upload.uploadedBy || '—'}</td>
        <td>{upload.filename}<br/><small>{bytes(upload.sizeBytes)}</small></td><td>{day(upload.snapshotDate)}</td>
        <td><span className={'pill ' + statusPill[upload.status][0]}>{statusPill[upload.status][1]}</span>
          {upload.live && <><br/><span className="pill neutral">Aktif</span></>}</td>
        <td>{upload.error || (upload.summary ? summaryText(upload.summary) : '—')}</td>
        <td className="actions">
          {upload.hasFile && upload.status !== 'processing' && originalFile(upload.id)}
          {upload.live && fileAction('Ekspor Excel', `/api/snapshots/${upload.snapshotDate}/export`)}
        </td>
      </tr>)}</tbody></table></div>
      {!list.items.length && <p className="empty">Belum ada unggahan.</p>}
      <Pager offset={offset} total={list.total} onChange={setOffset}/>
    </section>
  </>;
}

function UserRow({user, self, call, onChanged}) {
  const [error, setError] = useState('');
  const [resetting, setResetting] = useState(false);
  const update = async body => {
    const result = await call(() => request(`/api/users/${user.id}`, {method: 'PATCH', body}), setError);
    if (result) onChanged();
    return result;
  };
  async function reset(event) {
    event.preventDefault();
    if (await update({password: new FormData(event.currentTarget).get('password')})) setResetting(false);
  }
  return <tr>
    <td>{user.username}{self && <> <span className="pill neutral">Anda</span></>}</td>
    <td>{user.fullName || '—'}</td>
    <td><select aria-label={`Peran ${user.username}`} value={user.role} disabled={self} onChange={e => update({role: e.target.value})}>
      {roles.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></td>
    <td><span className={'pill ' + (user.isActive ? 'green' : 'neutral')}>{user.isActive ? 'Aktif' : 'Nonaktif'}</span></td>
    <td>{when(user.lastLoginAt)}</td>
    <td className="actions">
      {!self && <button onClick={() => update({isActive: !user.isActive})}>{user.isActive ? 'Nonaktifkan' : 'Aktifkan'}</button>}
      {resetting
        ? <form className="inline-form" onSubmit={reset}>
            <input type="password" name="password" aria-label="Kata sandi baru" placeholder="Kata sandi baru" minLength={8} autoComplete="new-password" required/>
            <button className="primary">Simpan</button><button type="button" onClick={() => setResetting(false)}>Batal</button></form>
        : <button onClick={() => setResetting(true)}>Reset kata sandi</button>}
      {error && <small className="form-error" role="alert">{error}</small>}
    </td>
  </tr>;
}

function Users({user: me, onExpired}) {
  const call = useApi(onExpired);
  const [users, setUsers] = useState([]);
  const [error, setError] = useState('');
  const [formError, setFormError] = useState('');
  const [message, setMessage] = useState('');
  const load = useCallback(() => call(() => request('/api/users'), setError).then(result => result && setUsers(result)), [call]);
  useEffect(() => { load(); }, [load]);

  async function create(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const body = Object.fromEntries(new FormData(form));
    setMessage('');
    const created = await call(() => request('/api/users', {method: 'POST', body}), setFormError);
    if (created) {
      setMessage(`Pengguna ${created.username} dibuat.`);
      form.reset();
      load();
    }
  }

  return <>
    <section className="panel"><div className="panel-head"><div><h2>Tambah pengguna</h2>
      <p>Admin dapat melakukan semua tindakan. Uploader dapat mengunggah data. Viewer hanya dapat melihat dan mengekspor.</p></div></div>
      <form className="admin-form" onSubmit={create}>
        <label className="control">Nama pengguna<input name="username" autoComplete="off" pattern="[A-Za-z0-9._\-]{3,64}" required/></label>
        <label className="control">Nama lengkap<input name="fullName" maxLength={120}/></label>
        <label className="control">Peran<select name="role" defaultValue="viewer">{roles.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
        <label className="control">Kata sandi<input name="password" type="password" minLength={8} autoComplete="new-password" required/></label>
        <button className="primary">Tambah</button>
      </form>
      {formError && <p className="form-error" role="alert">{formError}</p>}
      {message && <p className="form-success" role="status">{message}</p>}
    </section>
    <section className="panel"><div className="panel-head"><div><h2>Daftar pengguna</h2>
      <p>Mengubah peran, menonaktifkan, atau mereset kata sandi langsung mengakhiri sesi pengguna tersebut.</p></div></div>
      {error && <p className="form-error" role="alert">{error}</p>}
      <div className="table-wrap"><table><thead><tr>
        {['Nama pengguna', 'Nama lengkap', 'Peran', 'Status', 'Login terakhir', 'Aksi'].map(h => <th key={h} scope="col">{h}</th>)}
      </tr></thead><tbody>{users.map(user => <UserRow key={user.id} user={user} self={user.id === me.id} call={call} onChanged={load}/>)}</tbody></table></div>
    </section>
  </>;
}

function details(row) {
  if (!row.details) return '—';
  return Object.entries(row.details).filter(([, value]) => value !== null && value !== '')
    .map(([key, value]) => `${key}: ${typeof value === 'object' ? JSON.stringify(value) : value}`).join(' · ') || '—';
}

function Audit({onExpired}) {
  const call = useApi(onExpired);
  const [filters, setFilters] = useState({username: '', action: '', date_from: '', date_to: ''});
  const [offset, setOffset] = useState(0);
  const [result, setResult] = useState({items: [], total: 0, actions: []});
  const [error, setError] = useState('');

  useEffect(() => {
    const query = new URLSearchParams({...Object.fromEntries(Object.entries(filters).filter(([, v]) => v)), limit: PAGE_SIZE, offset});
    call(() => request('/api/audit-logs?' + query), setError).then(data => data && setResult(data));
  }, [call, filters, offset]);

  const change = event => {
    setFilters({...filters, [event.target.name]: event.target.value});
    setOffset(0);
  };
  return <section className="panel">
    <form className="admin-form" onSubmit={event => event.preventDefault()}>
      <label className="control">Pengguna<input name="username" defaultValue="" onBlur={change} onKeyDown={e => e.key === 'Enter' && change(e)}/></label>
      <label className="control">Aksi<select name="action" value={filters.action} onChange={change}>
        <option value="">Semua</option>{result.actions.map(a => <option key={a} value={a}>{actionLabels[a] || a}</option>)}</select></label>
      <label className="control">Dari tanggal<input type="date" name="date_from" value={filters.date_from} onChange={change}/></label>
      <label className="control">Sampai tanggal<input type="date" name="date_to" value={filters.date_to} onChange={change}/></label>
    </form>
    {error && <p className="form-error" role="alert">{error}</p>}
    <div className="table-wrap"><table><thead><tr>
      {['Waktu', 'Pengguna', 'Aksi', 'Target', 'Rincian', 'Alamat IP'].map(h => <th key={h} scope="col">{h}</th>)}
    </tr></thead><tbody>{result.items.map(row => <tr key={row.id}>
      <td>{when(row.createdAt)}</td><td>{row.username || '—'}</td>
      <td>{actionLabels[row.action] || row.action}<br/><small>{row.action}</small></td>
      <td>{row.targetType ? `${row.targetType} ${row.targetId ?? ''}` : '—'}</td>
      <td className="audit-details">{details(row)}</td><td>{row.ipAddress || '—'}</td>
    </tr>)}</tbody></table></div>
    {!result.items.length && <p className="empty">Tidak ada catatan untuk filter ini.</p>}
    <Pager offset={offset} total={result.total} onChange={setOffset}/>
  </section>;
}

export function AdminPage({id, user, onExpired, onUploaded}) {
  if (id === 'uploads') return <Uploads onExpired={onExpired} onUploaded={onUploaded}/>;
  if (id === 'users') return <Users user={user} onExpired={onExpired}/>;
  return <Audit onExpired={onExpired}/>;
}
