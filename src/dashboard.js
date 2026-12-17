import {matrixCheck, ageClassLabel, conditions, matrixOutcome} from './lifetime.js';
import {download, request} from './api.js';

export const pages = {
  summary: ['Ringkasan', 'Distribusi Last Wellness aset per PLTA dan lima prioritas tinjauan teratas.', '◫'],
  priority: ['Prioritas Tinjauan', 'Lima kategori berdasarkan Top 30% ACR dan riwayat WO EM/CM serta CD, diurutkan dari ACR terbesar.', '≡'],
  quality: ['Kualitas Data', 'Usia Last Engineering Judgement dan pemeriksaan kelengkapan data aset.', '◇'],
  detail: ['Detail Aset', 'Telusuri satu KKS dan kronologi kejadian yang tercatat untuk aset tersebut.', '⌕'],
  history: ['Riwayat Wellness', 'Distribusi dan perpindahan status Last Wellness antar-tanggal data.', '◷'],
};
const plants = ['Batang Agam', 'Singkarak', 'Maninjau'];
const statuses = [['MERAH', 'Merah', 'red'], ['KUNING', 'Kuning', 'yellow'], ['HIJAU', 'Hijau', 'green']];
const valid = new Set(statuses.map(([key]) => key));
const isAsset = row => /^\s*(?:\(\s*ASSET\s*\)|\[\s*ASSET\s*\])/i.test(row.desc ?? '');
const $ = selector => document.querySelector(selector);
const number = new Intl.NumberFormat('id-ID', {maximumFractionDigits: 2});
const decimal = new Intl.NumberFormat('id-ID', {minimumFractionDigits: 2, maximumFractionDigits: 2});
const percentage = new Intl.NumberFormat('id-ID', {style: 'percent', maximumFractionDigits: 1});
const localDate = new Intl.DateTimeFormat('id-ID', {day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC'});
const monthDate = new Intl.DateTimeFormat('id-ID', {month: 'short', year: '2-digit', timeZone: 'UTC'});
const e = value => String(value ?? '').replace(/[&<>"']/g, letter => ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'}[letter]));
const n = value => value == null ? '—' : number.format(value);
const day = value => value ? localDate.format(new Date(value.slice(0, 10) + 'T00:00Z')) : '—';
const time = value => value ? day(value) + (value.includes('T') ? ' · ' + value.slice(11, 16).replace(':', '.') : '') : '—';
const statusLabel = key => statuses.find(([id]) => id === key)?.[1] || 'Tanpa status valid';
const badge = key => `<span class="pill ${statuses.find(([id]) => id === key)?.[2] || 'neutral'}">${statusLabel(key)}</span>`;
// Detail Aset: a valid status as a badge; without one, "Check Status Wellness" for an asset (description starts
// with (ASSET) or [ASSET]) and "-" for anything else (system, component), which has no Wellness status.
const wellnessField = (row, official) => valid.has(official?.wellness) ? badge(official.wellness)
  : isAsset(official || row || {}) ? '<span class="pill orange">Check Status Wellness</span>' : '-';
const fmtAcr = value => value == null ? '—' : decimal.format(value);
const kksLink = kks => kks ? `<a class="kks" href="#detail/${encodeURIComponent(kks)}">${e(kks)}</a>` : '—';
const locationLabel = row => `${row.plant || 'PLTA tidak diketahui'} · ${row.unit || 'Unit tidak diketahui'}`;
// Tindak Lanjut (column N) lists work orders such as "EM (1x)" or "CD (3x)"; older snapshots also held other notes.
const shownPoints = points => (points || []).filter(point => !/^\s*(?:selisih umur|ada riwayat fo|riwayat fo lebih dari)/i.test(point));
const pointLabel = point => /^(?:EM|CM|CD)\b/i.test(point) ? 'WO ' + point : point;
const list = points => shownPoints(points).length ? `<ul>${shownPoints(points).map(point => `<li>${e(pointLabel(point))}</li>`).join('')}</ul>` : '—';
// WO EM & CM count as non-tactical maintenance, WO CD as tactical maintenance.
const priorityGroups = [
  ['Top 30% ACR', 'Ada WO EM/CM', 'red'], ['Top 30% ACR', 'Ada WO CD', 'red'],
  ['Di luar Top 30% ACR', 'Ada WO EM/CM', 'orange'], ['Di luar Top 30% ACR', 'Ada WO CD', 'orange'],
  ['Tanpa riwayat WO', 'ACR tertinggi', ''],
];
const groupLabel = id => id ? `${id}. ${priorityGroups[id - 1][0]} · ${priorityGroups[id - 1][1]}` : '—';
const empty = (message = 'Tidak ada hasil untuk filter ini.') => `<p class="empty">${e(message)}</p>`;

let data, maximo, sheet, foByKey, srByKey, woByKey, issues;
let page = 'summary';
let asset = '';
const filters = {plant:'', unit:'', search:'', from:'', to:'', top:'', mpi:'', wo:'', wellness:'', sort:''};
// Prioritas Tinjauan filters, read from the Tindak Lanjut points.
const historyFilters = [
  ['wellness', 'Status Wellness', [['MERAH', 'Merah'], ['KUNING', 'Kuning'], ['HIJAU', 'Hijau']]],
  ['top', 'Top 30% ACR', [['top', 'Top 30% ACR'], ['no', 'Bukan Top 30%']]],
  ['mpi', 'Top 10% MPI', [['top', 'Top 10% MPI'], ['no', 'Bukan Top 10%']]],
  ['wo', 'Riwayat WO', [['nt', 'Ada WO EM/CM'], ['cd', 'Ada WO CD'], ['none', 'Tanpa riwayat WO']]],
];
// Order inside each priority group. Default: criticality (ACR); the others look at technical condition.
const prioritySorts = [['', 'ACR tertinggi (default)', 'ACR terbesar'], ['mpi', 'MPI tertinggi', 'MPI terbesar'],
  ['wo', 'Jumlah WO terbanyak', 'jumlah WO terbanyak']];
// Tindak Lanjut points such as "EM (2x)"; a point without a count is one WO.
const woCount = row => (row.points || []).reduce((sum, point) => {
  const match = /^\s*(?:EM|CM|CD)\b(?:.*?\((\d+)\s*x\))?/i.exec(point);
  return sum + (match ? Number(match[1] || 1) : 0);
}, 0);
const sortValue = value => value == null ? -Infinity : value;
function sortPriority(rows) {
  if (!filters.sort) return rows;
  const key = filters.sort === 'mpi' ? row => sortValue(row.sheetMpi) : woCount;
  return [...rows].sort((a, b) => a.group - b.group || key(b) - key(a) || sortValue(b.sheetAcr) - sortValue(a.sheetAcr) || a.kks.localeCompare(b.kks));
}
function historyKinds(row) {
  const points = (row.points || []).map(point => point.toUpperCase());
  const wo = points.join(' ');
  return {nt: /\b(?:EM|CM)\b/.test(wo), cd: /\bCD\b/.test(wo)};
}
// An Engineering Judgement within 90 days of the data date counts as already reviewed. A WO EM/CM reported after
// the Judgement brings the asset back to the review list.
const reviewedDays = 90;
const reviewWindow = () => reviewedDays;
const addDays = (value, days) => new Date(Date.parse(value.slice(0, 10) + 'T00:00Z') + days * 86400000).toISOString().slice(0, 10);
const newEmCm = kks => {
  const judgement = maximo.get(kks)?.judgement;
  return Boolean(judgement) && (woByKey.get(kks) || []).some(w => ['EM', 'CM'].includes(woKind(w)) && w.date && w.date.slice(0, 10) > judgement.slice(0, 10));
};
const judgementAge = kks => { const judgement = maximo.get(kks)?.judgement; return judgement ? dayDifference(judgement, data.snapshot) : null; };
const isReviewed = row => {
  const age = judgementAge(row.kks);
  return age != null && age <= reviewWindow(row.kks) && !newEmCm(row.kks);
};
function matchHistory(row) {
  const kinds = historyKinds(row);
  return (!filters.top || (filters.top === 'top') === Boolean(row.top))
    && (!filters.mpi || (filters.mpi === 'top') === Boolean(row.topMpi))
    && (!filters.wo || (filters.wo === 'none' ? !kinds.nt && !kinds.cd : kinds[filters.wo]))
    && (!filters.wellness || (maximo.get(row.kks)?.wellness ?? row.wellness) === filters.wellness);
}
// Age category (M/T/ST) has not been updated for a long time: shown only after the user confirms.
let ageCategory = 'hidden';
const setAgeCategory = state => { ageCategory = state; renderContent(); };
function ageCategoryControl() {
  if (ageCategory === 'asking') return `<span class="age-confirm" role="alert">Kategori umur (M/T/ST) sudah lama tidak diperbarui dan bisa berbeda dengan umur operasi saat ini. Tampilkan sebagai referensi?
    <button type="button" ${act(() => setAgeCategory('shown'))}>Ya, tampilkan</button>
    <button type="button" ${act(() => setAgeCategory('hidden'))}>Batal</button></span>`;
  return ageCategory === 'shown'
    ? `<button type="button" ${act(() => setAgeCategory('hidden'))}>Sembunyikan kategori umur</button>`
    : `<button type="button" ${act(() => setAgeCategory('asking'))}>Tampilkan kategori umur (M/T/ST)</button>`;
}
// A confirmed category is always shown, without the warning. An unconfirmed (outdated) recorded category is shown
// only after the user accepts the warning.
const ageCategoryNote = (unit, control = false) => {
  if (!unit?.ageCategory) return '';
  loadAgeChecks();
  const check = latestCheck(unit.kks), confirmed = confirmedOf(check);
  if (confirmed) return `<br><span class="pill green" title="Dikonfirmasi ${e(check.fullName || check.username)}, ${stamp(check.createdAt)}">${e(ageLabel(confirmed))}</span> <small class="muted">dikonfirmasi</small>`;
  if (ageCategory !== 'shown') return control ? `<br>${ageCategoryControl()}` : '';
  return `<br><span class="pill neutral" title="Data kategori umur belum diperbarui">${e(ageLabel(unit.ageCategory))}</span> <small class="muted">belum dikonfirmasi</small>`;
};
// Confirmations that the age category still matches today: who confirmed, when, and the decision.
let canConfirm = false;
let ageChecks = null, allAgeChecks = [], ageChecksState = 'idle', ageChecksError = '';
const ageMessages = {};
const decisionLabel = {sesuai:'Sama dengan data', tidak_sesuai:'Berbeda dari data'};
const ageLabel = code => code ? `${ageClassLabel[code] || code} (${code})` : '—';
// Older confirmations only said whether the recorded category still matched.
const confirmedOf = check => check?.confirmed || (check?.decision === 'sesuai' ? check.category : '');
function loadAgeChecks(force = false) {
  if (ageChecksState === 'loading' || (ageChecksState === 'ready' && !force)) return;
  ageChecksState = 'loading';
  request('/api/age-confirmations').then(rows => {
    allAgeChecks = rows;
    ageChecks = group(rows, row => row.kks);
    ageChecksState = 'ready';
    renderContent();
  }).catch(err => {
    ageChecksState = 'error';
    ageChecksError = err.message;
    renderContent();
  });
}
// Server timestamps carry a time zone; show them in the viewer's local time.
const stampFormat = new Intl.DateTimeFormat('id-ID', {day:'numeric', month:'short', year:'numeric', hour:'2-digit', minute:'2-digit'});
const stamp = value => value && !Number.isNaN(Date.parse(value)) ? stampFormat.format(new Date(value)) : '—';
const latestCheck = kks => ageChecks?.get(kks)?.[0] || null;
const decisionPill = check => `<span class="pill ${check.decision === 'sesuai' ? 'green' : 'red'}">${e(decisionLabel[check.decision] || check.decision)}</span>`;
const checkBadge = check => check
  ? `${e(ageLabel(confirmedOf(check)))} ${decisionPill(check)}<br><small class="muted">${e(check.fullName || check.username)} · ${stamp(check.createdAt)}</small>`
  : '<span class="pill neutral">Belum dikonfirmasi</span>';
async function confirmAge(kks) {
  const note = document.getElementById('age-note')?.value || '';
  const confirmed = document.getElementById('age-confirmed')?.value || '';
  if (!confirmed) { ageMessages[kks] = 'Pilih kategori umur terlebih dahulu.'; renderContent(); return; }
  ageMessages[kks] = 'Menyimpan…';
  renderContent();
  try {
    await request('/api/age-confirmations', {method:'POST', body:{kks, category:sheet.get(kks)?.ageCategory || '', confirmed, note}});
    ageMessages[kks] = 'Konfirmasi tersimpan.';
    loadAgeChecks(true);
  } catch (err) {
    ageMessages[kks] = 'Gagal menyimpan: ' + err.message;
    renderContent();
  }
}
function ageCard(kks) {
  const unit = sheet.get(kks);
  if (!unit?.ageCategory) return '';
  loadAgeChecks();
  const history = ageChecks?.get(kks) || [];
  const category = `${ageClassLabel[unit.ageCategory] || unit.ageCategory} (${unit.ageCategory})`;
  const body = ageChecksState === 'error' ? empty('Riwayat konfirmasi gagal dimuat: ' + ageChecksError)
    : ageChecksState !== 'ready' ? empty('Memuat riwayat konfirmasi…')
    : !history.length ? empty('Belum ada konfirmasi untuk aset ini.')
    : table('age-history', ['Tanggal', 'Akun', 'Kategori tercatat', 'Kategori dikonfirmasi', 'Catatan'], history.map(row => [
        stamp(row.createdAt), e(row.fullName ? `${row.fullName} (${row.username})` : row.username),
        e(ageLabel(row.category)), `${e(ageLabel(confirmedOf(row)))} ${decisionPill(row)}`, e(row.note) || '—']), {size:10, exportable:false});
  const current = confirmedOf(latestCheck(kks)) || unit.ageCategory;
  return `<section class="panel age-card"><div class="panel-head"><div><h2>Konfirmasi Kategori Umur</h2>
      <p>Kategori umur di data sudah lama tidak diperbarui. Pilih kategori umur operasi yang sesuai dengan kondisi saat ini.</p></div></div>
    <dl class="age-facts"><div><dt>Umur Operasi</dt><dd>${e(unit.operatingAge) || '—'}</dd></div>
      <div><dt>Kategori tercatat</dt><dd>${e(category)}</dd></div>
      <div><dt>Kategori terkonfirmasi</dt><dd>${ageChecksState === 'ready' ? checkBadge(latestCheck(kks)) : '…'}</dd></div></dl>
    ${canConfirm ? `<div class="age-actions">
      <label class="age-select">Kategori umur operasi<select id="age-confirmed">${['M', 'T', 'ST'].map(code =>
        `<option value="${code}"${ageChecksState === 'ready' && code === current ? ' selected' : ''}>${e(ageLabel(code))}</option>`).join('')}</select></label>
      <label>Catatan (opsional)<input id="age-note" maxlength="500" placeholder="mis. peralatan diganti tahun 2020"></label>
      <button type="button" ${act(() => confirmAge(kks))}>Simpan konfirmasi</button>
      <small role="status">${e(ageMessages[kks] || '')}</small></div>` : '<p class="muted">Konfirmasi dilakukan oleh akun Admin atau Uploader.</p>'}
    <h3>Riwayat konfirmasi</h3>${body}</section>`;
}
function agePanel() {
  loadAgeChecks();
  if (ageChecksState !== 'ready') return panel('Konfirmasi Kategori Umur', ageChecksState === 'error'
    ? empty('Riwayat konfirmasi gagal dimuat: ' + ageChecksError) : empty('Memuat konfirmasi…'));
  const assets = [...sheet.values()].filter(row => row.ageCategory && match(row));
  const status = row => latestCheck(row.kks)?.decision || 'belum';
  const counts = key => assets.filter(row => status(row) === key).length;
  const chosen = drill.ageStatus ? assets.filter(row => status(row) === drill.ageStatus) : assets;
  const pick = key => showDrill(drill.ageStatus === key ? {} : {ageStatus:key}, 'age-rows');
  const events = allAgeChecks.filter(row => match(sheet.get(row.kks) || maximo.get(row.kks) || {kks:row.kks}));
  return `<section class="panel"><div class="panel-head"><div><h2>Konfirmasi Kategori Umur</h2>
      <p>Kategori umur (M/T/ST) di data sudah lama tidak diperbarui. Kategori terkonfirmasi terakhir per aset; konfirmasi dilakukan di Detail Aset.</p></div></div>
    <div class="metrics">${[['belum', 'Belum dikonfirmasi', ''], ['sesuai', 'Sama dengan data', 'green'], ['tidak_sesuai', 'Berbeda dari data', 'red']].map(([key, label, color]) =>
      metric(label, n(counts(key)), drill.ageStatus === key ? 'Dipilih' : 'Pilih untuk melihat daftar', color, () => pick(key))).join('')}</div>
    ${table('age-rows', ['KKS', 'PLTA / Unit', 'Deskripsi', 'Umur Operasi', 'Kategori tercatat', 'Kategori terkonfirmasi', ''],
      chosen.map(row => [kksLink(row.kks), e(locationLabel(row)), e(row.desc) || '—', e(row.operatingAge) || '—',
        e(`${ageClassLabel[row.ageCategory] || row.ageCategory} (${row.ageCategory})`), checkBadge(latestCheck(row.kks)),
        `<a class="kks" href="#detail/${encodeURIComponent(row.kks)}">Konfirmasi</a>`]), {size:10, exportable:false})}
    <h3>Riwayat konfirmasi terbaru</h3>
    ${events.length ? table('age-events', ['Tanggal', 'Akun', 'KKS', 'Kategori tercatat', 'Kategori dikonfirmasi', 'Catatan'], events.map(row => [
      stamp(row.createdAt), e(row.fullName ? `${row.fullName} (${row.username})` : row.username), kksLink(row.kks),
      e(ageLabel(row.category)), `${e(ageLabel(confirmedOf(row)))} ${decisionPill(row)}`, e(row.note) || '—']), {size:10}) : empty('Belum ada konfirmasi.')}
  </section>`;
}
let drill = {};
let grouping = 'asset';
const foDetail = {plant: '', machine: ''};
let repeatFO;
let historyFrom = '';
let historyTo = '';
let previewFrom = '';
let previewTo = '';
const pagesOfTables = new Map();
let actions = [];
let externalPages = new Set();

function act(callback) {
  return `data-action="${actions.push(callback) - 1}"`;
}

function group(rows, key) {
  const groups = new Map();
  for (const row of rows) {
    const id = key(row);
    if (!groups.has(id)) groups.set(id, []);
    groups.get(id).push(row);
  }
  return groups;
}

const byKey = rows => new Map(rows.map(row => [row.kks, row]));
const losses = rows => rows.reduce((total, row) => total + (row.mwh ?? 0), 0);

function match(row, includeSearch = true) {
  const needle = filters.search.trim().toUpperCase();
  return (!filters.plant || row.plant === filters.plant)
    && (!filters.unit || row.unit === filters.unit)
    && (!includeSearch || !needle || (row.kks || '').includes(needle.replace(/\s/g, '')) || (row.desc || '').toUpperCase().includes(needle));
}

function inRange(value) {
  if (!filters.from && !filters.to) return true;
  if (!value) return false;
  const date = value.slice(0, 10);
  return (!filters.from || date >= filters.from) && (!filters.to || date <= filters.to);
}

function selectOptions(options, selected) {
  return options.map(([value, label]) => `<option value="${e(value)}" ${value === selected ? 'selected' : ''}>${e(label)}</option>`).join('');
}

function renderFilters() {
  if (!data) return;
  const eventPage = false;
  const rows = page === 'priority' ? data.unitRows : [...data.maximo, ...data.unitRows, ...data.fo, ...data.sr];
  const scoped = rows.filter(row => !filters.plant || row.plant === filters.plant);
  const units = [...new Set(scoped.filter(row => row.plant).map(row => row.unit).filter(unit => unit && unit !== 'Unit tidak diketahui'))].sort();
  if (!units.includes(filters.unit)) filters.unit = '';
  const selection = (id, label, values) => `<label>${label}<select data-filter="${id}">${selectOptions([['', 'Semua'], ...values.map(value => [value, value])], filters[id])}</select></label>`;
  if (page === 'priority') {
    $('#filters').innerHTML = `<div class="filters">
    ${historyFilters.map(([id, label, options]) => `<label>${label}<select data-filter="${id}">${selectOptions([['', 'Semua'], ...options], filters[id])}</select></label>`).join('')}
    ${selection('plant', 'PLTA', plants)}
    ${selection('unit', 'Unit', units)}
    <label class="search">KKS<input type="search" id="search" data-filter="search" value="${e(filters.search)}" placeholder="Cari KKS atau deskripsi"></label>
    <label>Urutkan per kategori<select data-filter="sort">${selectOptions(prioritySorts.map(([value, label]) => [value, label]), filters.sort)}</select></label>
    <button type="button" id="reset">Reset filter</button>
  </div>`;
    return;
  }
  $('#filters').innerHTML = `<div class="filters">
    ${selection('plant', 'PLTA', plants)}
    ${selection('unit', 'Unit', units)}
    <label class="search">KKS atau deskripsi<input type="search" id="search" data-filter="search" value="${e(filters.search)}" placeholder="Cari aset" ${page === 'detail' ? 'list="keys"' : ''}></label>
    ${eventPage ? `<label>Dari tanggal<input type="date" data-filter="from" value="${e(filters.from)}"></label><label>Sampai tanggal<input type="date" data-filter="to" value="${e(filters.to)}"></label>` : ''}
    <button type="button" id="reset">Reset filter</button>
    ${page === 'detail' ? '<datalist id="keys"></datalist>' : ''}
  </div>`;
}

function showDrill(next, tableId) {
  drill = next;
  pagesOfTables.clear();
  renderContent();
  if (tableId) document.getElementById(tableId)?.scrollIntoView({block:'start'});
}

function panel(title, body, note = '', extra = '', id = '') {
  return `<section class="panel" ${id ? `id="${id}"` : ''}>
    <div class="panel-head"><div><h2>${title}</h2>${note ? `<p>${note}</p>` : ''}</div>${extra}</div>${body}</section>`;
}

function metric(label, value, sub = '', color = '', callback) {
  const tag = callback ? 'button' : 'article';
  return `<${tag} class="metric ${color}" ${callback ? `type="button" ${act(callback)}` : ''}><span>${label}</span><strong>${value}</strong>${sub ? `<small>${sub}</small>` : ''}</${tag}>`;
}

async function exportTable(format, id, headers, rows) {
  const template = document.createElement('template');
  const plain = html => {
    template.innerHTML = String(html).replaceAll('</li>', ' | ').replaceAll('<br>', ' ').replaceAll('</span>', ' ');
    return template.content.textContent.trim().replace(/ \|$/, '');
  };
  const status = document.getElementById(id + '-export-status');
  if (status) status.textContent = 'Menyiapkan file…';
  try {
    await download('/api/exports/table', {method:'POST', body:{
      format, page, table:id, title:pages[page][0], snapshot:data.snapshot, filters:activeFilterText(),
      headers:headers.map(plain), rows:rows.map(row => row.map(plain)),
    }});
    if (status) status.textContent = '';
  } catch (err) {
    if (status) status.textContent = 'Ekspor gagal: ' + err.message;
  }
}

// "Hasil Asset Wellness" report (PPTX / Excel): status counts per PLTA unit for one or two periods.
const reportPlants = ['Singkarak', 'Maninjau', 'Batang Agam'];
function reportRows(keys, states) {
  const units = new Map();
  for (const kks of keys) {
    const row = sheet.get(kks) || maximo.get(kks);
    if (!row?.plant) continue;
    const label = `${row.plant} · ${row.unit || 'Common'}`;
    if (!units.has(label)) units.set(label, {plant:row.plant, unit:row.unit || 'Common', keys:[]});
    units.get(label).keys.push(kks);
  }
  const order = item => [reportPlants.indexOf(item.plant), item.unit === 'Common' ? '' : item.unit];
  return [...units.entries()].sort(([, a], [, b]) => {
    const [pa, ua] = order(a), [pb, ub] = order(b);
    return pa - pb || ua.localeCompare(ub, 'id', {numeric:true});
  }).map(([label, item]) => ({label, counts:states.map(state =>
    ['HIJAU', 'KUNING', 'MERAH'].map(status => item.keys.filter(kks => state(kks) === status).length))}));
}
// Per-asset rows for the PLTA sheets of the Excel report, with values as Detail Aset shows them. Rencana Tindak
// Lanjut is left blank where the status changed between the two dates; otherwise it is the Rekomendasi Program.
async function reportAssets(keys, states) {
  if (ageChecksState !== 'ready') {
    try {
      allAgeChecks = await request('/api/age-confirmations');
      ageChecks = group(allAgeChecks, row => row.kks);
      ageChecksState = 'ready';
    } catch { /* export without confirmations: every category counts as unconfirmed */ }
  }
  return keys.filter(kks => sheet.has(kks)).map(kks => {
    const unit = sheet.get(kks), official = maximo.get(kks), confirmed = confirmedOf(latestCheck(kks));
    const last = states.at(-1)(kks), first = states[0](kks);
    const changed = states.length === 2 && first && last && first !== last;
    return {plant:unit.plant, kks, desc:official?.desc || unit.desc || '', condition:unit.condition || '',
      conditionCategory:unit.conditionCategory || '', age:unit.operatingAge || '', ageCategory:confirmed || unit.ageCategory || '',
      ageConfirmed:Boolean(confirmed), plan:changed ? '' : official?.program || '', spare:unit.spare || '', wellness:last || '',
      acr:unit.sheetAcr ?? null, mpi:unit.sheetMpi ?? null, judgement:official?.judgement ? day(official.judgement) : ''};
  });
}
async function exportReport(format, {periods, keys, states, subtitle}) {
  const status = document.getElementById('report-export-status');
  if (status) status.textContent = 'Menyiapkan file…';
  try {
    await download('/api/exports/wellness-report', {method:'POST', body:{
      format, page, title:periods.length === 2 ? 'Perbandingan Asset Wellness' : 'Hasil Asset Wellness', subtitle, periods, rows:reportRows(keys, states),
      downloadedAt:stampFormat.format(new Date()), assets:format === 'xlsx' ? await reportAssets(keys, states) : [],
    }});
    if (status) status.textContent = '';
  } catch (err) {
    if (status) status.textContent = 'Ekspor gagal: ' + err.message;
  }
}
const reportButtons = build => `<span class="report-buttons">
  <button type="button" ${act(() => exportReport('pptx', build()))}>Unduh PPTX</button>
  <button type="button" ${act(() => exportReport('xlsx', build()))}>Unduh Excel</button>
  <small id="report-export-status" role="status"></small></span>`;
// Word table of the assets whose status changed: No., Kode Aset, Kondisi Terkini (blank), Tindak Lanjut (Rekomendasi Program).
// Deskripsi and Tindak Lanjut come from the data of date B; a dummy date B uses the latest actual data.
async function exportChanges(periods, assets, subtitle, dateB) {
  const status = document.getElementById('changes-export-status');
  if (status) status.textContent = 'Menyiapkan file…';
  try {
    let source = maximo, sourceDate = data.snapshot;
    if (dateB && dateB !== data.snapshot) {
      const other = await request('/api/dashboard?date=' + encodeURIComponent(dateB));
      source = new Map(other.maximo.map(row => [row.kks, row]));
      sourceDate = dateB;
    }
    const describe = kks => source.get(kks)?.desc || sheet.get(kks)?.desc || '';
    await download('/api/exports/wellness-changes', {method:'POST', body:{
      page, periods, subtitle, source:day(sourceDate),
      rows:assets.map(kks => ({kks, desc:describe(kks), program:source.get(kks)?.program || ''})),
    }});
    if (status) status.textContent = '';
  } catch (err) {
    if (status) status.textContent = 'Ekspor gagal: ' + err.message;
  }
}
const changesButton = (periods, assets, subtitle, dateB) => `<span class="report-buttons">
  <button type="button" ${act(() => exportChanges(periods, assets, subtitle, dateB))} ${assets.length ? '' : 'disabled'}>Unduh Word</button>
  <small id="changes-export-status" role="status"></small></span>`;
const filterNote = () => { const text = activeFilterText().replace('Filter aktif · ', ''); return text === 'Semua data' ? '' : ' · Filter: ' + text; };

async function copyTable(id, headers, rows) {
  const template = document.createElement('template');
  const plain = html => {
    template.innerHTML = String(html);
    return template.content.textContent.trim();
  };
  const values = [headers, ...rows].map(row => row.map(plain));
  const html = '<table border="1" cellpadding="5" style="border-collapse:collapse">'
    + values.map((row, index) => {
      const tag = index ? 'td' : 'th';
      return '<tr>' + row.map(cell => `<${tag} style="border:1px solid #777">${e(cell)}</${tag}>`).join('') + '</tr>';
    }).join('') + '</table>';
  const tsv = values.map(row => row.join('\t')).join('\n');
  let copied = false;
  try {
    await navigator.clipboard.write([new ClipboardItem({
      'text/html': new Blob([html], {type:'text/html'}),
      'text/plain': new Blob([tsv], {type:'text/plain'}),
    })]);
    copied = true;
  } catch {
    const onCopy = event => {
      if (!event.clipboardData) return;
      event.clipboardData.setData('text/html', html);
      event.clipboardData.setData('text/plain', tsv);
      event.preventDefault();
      copied = true;
    };
    document.addEventListener('copy', onCopy);
    try {
      document.execCommand('copy');
    } finally {
      document.removeEventListener('copy', onCopy);
    }
  }
  const status = document.getElementById(id + '-copy-status');
  if (status) status.textContent = copied
    ? 'Tabel disalin. Tempel di Word atau Google Docs.'
    : 'Tabel gagal disalin. Periksa izin clipboard di browser.';
}

function table(id, headers, rows, {size = 20, className = '', exportable = true, copyable = false} = {}) {
  if (!rows.length) return empty();
  const index = Math.min(pagesOfTables.get(id) || 0, Math.ceil(rows.length / size) - 1);
  const slice = rows.slice(index * size, (index + 1) * size);
  const change = next => {
    pagesOfTables.set(id, next);
    renderContent();
    document.getElementById(id)?.scrollIntoView({block:'nearest'});
  };
  return `<div id="${id}">
  <div class="table-wrap"><table class="${className}">
  <thead><tr>${headers.map(header => `<th scope="col">${header}</th>`).join('')}</tr></thead>
  <tbody>${slice.map(row => `<tr${row.highlight ? ' class="highlight"' : ''}>${row.map(cell => `<td>${cell}</td>`).join('')}</tr>`).join('')}</tbody></table></div>
  <div class="pager"><small>${n(index * size + 1)}–${n(index * size + slice.length)} dari ${n(rows.length)}</small>
    ${rows.length > size ? `<button ${index === 0 ? 'disabled' : act(() => change(index - 1))}>Sebelumnya</button><button ${(index + 1) * size >= rows.length ? 'disabled' : act(() => change(index + 1))}>Berikutnya</button>` : ''}
    ${exportable ? `<button ${act(() => exportTable('csv', id, headers, rows))}>Ekspor CSV</button>
      <button ${act(() => exportTable('xlsx', id, headers, rows))}>Ekspor Excel</button>
      <small id="${id}-export-status" role="status"></small>` : ''}
    ${copyable ? `<button type="button" ${act(() => copyTable(id, headers, rows))}>Salin sebagai tabel</button>
      <small id="${id}-copy-status" role="status"></small>` : ''}
  </div></div>`;
}

function horizontal(items, {max = Math.max(1, ...items.map(item => item.value)), suffix = '', pareto = false} = {}) {
  if (!items.length) return empty();
  return `<div class="horizontal ${pareto ? 'pareto' : ''}">${items.map(item => {
    const tag = item.click ? 'button' : 'div';
    const label = item.display || n(item.value) + suffix;
    const width = Math.max(0, Math.min(100, item.value / max * 100));
    return `<${tag} class="bar-row ${item.color ? 'bar-' + item.color : ''}" ${item.click ? act(item.click) : ''}>
      <span>${e(item.label)}</span><span class="track" aria-hidden="true"><span class="fill" style="--width:${width}%"></span>${pareto ? `<span class="dot" style="--at:${item.cumulative * 100}%"></span>` : ''}</span>
      <strong>${label}</strong>${pareto ? `<small>${percentage.format(item.cumulative)}</small>` : ''}</${tag}>`;
  }).join('')}</div>`;
}

function calendar(min, max) {
  if (!min || !max || min > max) return [];
  const start = new Date(min + '-01T00:00Z');
  const result = [];
  for (let count = 0; start.toISOString().slice(0, 7) <= max && count < 120; count++) {
    result.push(start.toISOString().slice(0, 7));
    start.setUTCMonth(start.getUTCMonth() + 1);
  }
  return result;
}

function activeFilterText() {
  const active = page === 'priority'
    ? [...historyFilters.map(([id, , options]) => options.find(([value]) => value === filters[id])?.[1]), filters.plant, filters.unit, filters.search.trim(),
      filters.sort && 'Urutan ' + prioritySorts.find(([value]) => value === filters.sort)[2]]
    : [filters.plant, filters.unit, filters.search.trim()];
  return 'Filter aktif · ' + (active.filter(Boolean).join(' / ') || 'Semua data');
}

const priorityHeaders = ['Kategori', 'PLTA / Unit', 'KKS', 'Deskripsi Aset', 'Last Wellness', 'ACR Unit', 'MPI Unit', 'Tindak Lanjut', 'Umur Operasi'];
const priorityCells = row => [`<span class="pill ${priorityGroups[row.group - 1]?.[2] || 'neutral'}">${n(row.group)}</span>`, e(locationLabel(row)), kksLink(row.kks), `<a class="asset-name" href="#detail/${encodeURIComponent(row.kks)}">${e(row.desc) || 'Detail aset'}</a>`, badge(maximo.get(row.kks)?.wellness ?? row.wellness)
,
  fmtAcr(row.sheetAcr) + (row.top ? '<br><span class="pill orange">Top 30% ACR</span>' : ''),
  fmtAcr(row.sheetMpi) + (row.topMpi ? '<br><span class="pill orange">Top 10% MPI</span>' : ''),
  list(row.points), (e(row.operatingAge) || '—') + ageCategoryNote(row)];

const pieColors = {red:'#cc4e63', yellow:'#db9e19', green:'#36a678'};
function pie(plant, items) {
  const total = items.reduce((sum, item) => sum + item.value, 0);
  let angle = -Math.PI / 2;
  const point = (a, r) => `${(50 + r * Math.cos(a)).toFixed(3)} ${(50 + r * Math.sin(a)).toFixed(3)}`;
  const slices = items.filter(item => item.value).map(item => {
    const share = item.value / total;
    const title = `<title>${e(item.label)} · ${n(item.value)} aset (${percentage.format(share)})</title>`;
    if (share >= 0.9999) return `<circle cx="50" cy="50" r="47" fill="${pieColors[item.color]}" ${act(item.click)}>${title}</circle>`;
    const end = angle + share * 2 * Math.PI;
    const path = `<path d="M50 50L${point(angle, 47)}A47 47 0 ${share > .5 ? 1 : 0} 1 ${point(end, 47)}Z" fill="${pieColors[item.color]}" ${act(item.click)}>${title}</path>`;
    angle = end;
    return path;
  }).join('');
  return `<div class="chart-group pie-group"><h3>PLTA ${e(plant)}</h3>
    ${total ? `<svg class="pie" viewBox="0 0 100 100" role="img" aria-label="Distribusi Wellness PLTA ${e(plant)}">${slices}</svg>` : empty('Tidak ada aset dalam filter.')}
    <div class="pie-legend">${items.map(item => `<button type="button" class="bar-${item.color}" ${act(item.click)}><span class="swatch"></span>${e(item.label)}<strong>${n(item.value)}</strong><small>${total ? percentage.format(item.value / total) : '—'}</small></button>`).join('')}</div>
    <small>${n(total)} aset</small></div>`;
}

function summary() {
  // Every KKS Number in the BS, BB and BM sheets counts (ASSET and COMPONENT rows alike).
  const rows = data.unitRows.filter(row => match(row)).map(row => ({
    ...row,
    wellness: row.summaryWell,
    operation: maximo.get(row.kks)?.operation,
  }));
  const total = rows.filter(row => valid.has(row.wellness)).length;
  const withoutStatus = rows.filter(row => !valid.has(row.wellness));
  const count = key => rows.filter(row => row.wellness === key).length;
  const set = (wellness, plant = '') => showDrill({wellness, plant}, 'wellness-rows');
  const selected = drill.wellness === 'invalid' && !withoutStatus.length ? '' : drill.wellness;
  const detailRows = (selected === 'invalid' ? withoutStatus : rows).filter(row => (!drill.plant || row.plant === drill.plant)
    && (selected === 'invalid' ? !valid.has(row.wellness) : selected === 'valid' ? valid.has(row.wellness) : row.wellness === selected));
  const groups = plants.map(plant => [plant, statuses.map(([key,label,color]) => ({
    label, color, value: rows.filter(row => row.plant === plant && row.wellness === key).length,
    click: () => set(key, plant),
  }))]);
  const pieOrder = ['Singkarak', 'Maninjau', 'Batang Agam'];
  const totals = statuses.map(([key, label, color]) => ({label, color, value: count(key), click: () => set(key)}));
  const preview = data.priority.filter(row => match(row) && !isReviewed(row)).slice(0, 5);
  return `<div class="metrics">
    ${statuses.map(([key,label,color]) => metric(label, n(count(key)), total ? percentage.format(count(key) / total) + ' dari status valid' : 'Penyebut 0', color, () => set(key))).join('')}
    ${metric('Total aset', n(rows.length), 'KKS Batang Agam, Singkarak, Maninjau', '', () => set('valid'))}
    ${withoutStatus.length ? metric('Tanpa status valid', n(withoutStatus.length), 'KKS tanpa Last Wellness', '', () => set('invalid')) : ''}
  </div>`
    + panel('Distribusi Wellness per PLTA', `<div class="chart-groups pies">${pieOrder.map(plant => pie(plant, groups.find(([name]) => name === plant)[1])).join('')}
      <div class="chart-group"><h3>Total Aset</h3>${horizontal(totals)}<small>${n(rows.length)} aset</small></div></div>`,
    'Pilih potongan grafik, status, atau batang untuk melihat daftar aset.',
    reportButtons(() => {
      const states = new Map(rows.map(row => [row.kks, row.wellness]));
      return {periods:[day(data.snapshot)], keys:rows.map(row => row.kks), states:[kks => states.get(kks)],
        subtitle:`UBP Bukittinggi · Ringkasan ${day(data.snapshot)}${filterNote()}`};
    }))
    + (selected ? panel(selected === 'invalid' ? 'Rincian Tanpa Status Valid' : 'Rincian Wellness', table('wellness-rows', ['KKS','PLTA / Unit','Deskripsi','Last Wellness','Status operasi'],
      detailRows.map(r => [kksLink(r.kks), e(locationLabel(r)), e(r.desc), wellnessField(r, maximo.get(r.kks) || r), e(r.operation) || '—'])),
    e((drill.plant ? drill.plant + ' · ' : '') + (selected === 'valid' ? 'Status valid' : statusLabel(selected))),
    `<button ${act(() => showDrill({}))}>Tutup rincian</button>`) : '')
    + panel('Pratinjau Prioritas Tinjauan', table('priority-preview', priorityHeaders, preview.map(priorityCells), {className:'priority-table', exportable:false}),
    'Lima aset teratas dari hasil yang sedang difilter.', '<a class="kks" href="#priority">Buka Prioritas Tinjauan</a>');
}

function priority() {
  const candidates = data.priority.filter(row => match(row) && matchHistory(row));
  const rows = sortPriority(candidates.filter(row => !isReviewed(row)));
  const reviewedRows = candidates.filter(isReviewed);
  const returned = candidates.filter(row => { const age = judgementAge(row.kks); return age != null && age <= reviewWindow(row.kks) && newEmCm(row.kks); }).length;
  const shown = drill.group ? rows.filter(row => row.group === drill.group) : rows;
  const pick = id => showDrill(drill.group === id ? {} : {group:id}, 'priority-rows');
  return `<div class="metrics priority-groups">${priorityGroups.map(([scope, rule, color], index) =>
      metric(`${index + 1}. ${scope}`, n(rows.filter(row => row.group === index + 1).length), rule + (drill.group === index + 1 ? ' · dipilih' : ''), color, () => pick(index + 1))).join('')}</div>`
    + panel('Daftar Prioritas Tinjauan', table('priority-rows', priorityHeaders, shown.map(priorityCells), {className:'priority-table'}),
    (drill.group ? e(groupLabel(drill.group)) + ' · ' : '')
    + `Batas Top 30% ACR ${fmtAcr(data.cutoff)} (${n(data.topCount)} aset)`
    + (data.mpiCutoff != null ? ` · Batas Top 10% MPI ${fmtAcr(data.mpiCutoff)} (${n(data.topMpiCount)} aset)` : '')
    + ` · dari ${n(data.size)} aset. Kelompok tetap saat difilter.`,
    ageCategoryControl() + (drill.group ? ` <button ${act(() => pick(drill.group))}>Tampilkan semua kategori</button>` : ''))
    + panel('Sudah Ditinjau', reviewedRows.length
      ? table('reviewed-rows', ['Kategori', 'PLTA / Unit', 'KKS', 'Deskripsi Aset', 'Last Engineering Judgement', 'Usia (hari)', 'Jadwal tinjau ulang'],
        reviewedRows.map(row => [e(groupLabel(row.group)), e(locationLabel(row)), kksLink(row.kks), e(row.desc) || '—',
          time(maximo.get(row.kks)?.judgement), n(judgementAge(row.kks)),
          day(addDays(maximo.get(row.kks).judgement, reviewedDays))]))
      : empty('Tidak ada aset yang dianggap sudah ditinjau.'),
      `Dikeluarkan dari daftar karena Engineering Judgement ≤${reviewedDays} hari sebelum ${day(data.snapshot)}. Ditinjau ulang ${reviewedDays} hari setelah Judgement terakhir, atau lebih cepat bila ada WO EM/CM setelah Judgement.`
      + (returned ? ` · ${n(returned)} aset kembali ke daftar karena WO EM/CM baru.` : ''))
    + `<p class="notice">Riwayat WO EM/CM dan CD dibaca dari Tindak Lanjut; satu kejadian sudah memenuhi kriteria. Di tiap kategori aset diurutkan dari ${prioritySorts.find(([value]) => value === filters.sort)[2]}${filters.sort ? ', lalu ACR terbesar' : ''}. Aset yang dianggap sudah ditinjau dipindahkan ke bagian Sudah Ditinjau.</p>`;
}

const foHeaders = ['Mulai', 'Berakhir', 'PLTA / Unit', 'KKS', 'Sistem', 'Uraian FO', 'Losses (MWh)', 'Action plan', 'Peringatan'];
const foCells = row => [time(row.start), time(row.end), e(locationLabel(row)), kksLink(row.kks), e(row.system) || '—',
  e(row.desc) || '—', n(row.mwh), e(row.action) || '—',
  repeatFO.has(row) ? '<span class="pill orange">FO berulang ≤1 tahun</span>' : '—'];
// Only WOs whose description names their type (EM, CM or CD) count, as in Tindak Lanjut; sub-tasks such as
// "PERSIAPAN PEKERJAAN" are left out.
const woKind = row => {
  const found = new Set((String(row.desc || '').toUpperCase().match(/\b(?:EM|CM|CD)\b/g) || []));
  return found.has(row.type) ? row.type : [...found].sort()[0] || '';
};
const woHeaders = ['Tanggal lapor', 'No. WO', 'Tipe', 'Uraian', 'Status', 'Selesai', 'No. SR'];
const woCells = row => [time(row.date), e(row.id) || '—', e(row.type) || '—', e(row.desc) || '—', e(row.status) || '—', time(row.finish), e(row.sr) || '—'];
const srHeaders = ['No. SR', 'Reported Date', 'PLTA / Unit', 'KKS', 'Uraian', 'Jenis', 'Status SR', 'WO', 'Status WO'];
const srCells = row => [e(row.id) || '—', time(row.date), e(locationLabel(row)), kksLink(row.kks), e(row.desc) || '—',
  e(row.type) || '—', e(row.status) || '—', e(row.wo) || '—', e(row.woStatus) || '—'];

function eventMonths(observed, defaultEnd = observed.at(-1)) {
  const start = observed[0];
  const end = defaultEnd;
  return calendar(filters.from?.slice(0, 7) || start, filters.to?.slice(0, 7) || end);
}

function repeatedFO(events) {
  const sameMachineAndKks = group(events.filter(row => row.kks && row.plant && /^Unit \d+$/.test(row.unit) && row.start),
    row => JSON.stringify([row.plant, row.unit, row.kks]));
  const repeated = new Set();
  for (const rows of sameMachineAndKks.values()) {
    const ordered = [...rows].sort((a, b) => a.start.localeCompare(b.start));
    for (let i = 1; i < ordered.length; i++) {
      const earlier = ordered[i - 1];
      const later = ordered[i];
      const priorYear = Number(later.start.slice(0, 4)) - 1;
      let monthDay = later.start.slice(5, 10);
      if (monthDay === '02-29' && new Date(Date.UTC(priorYear, 1, 29)).getUTCMonth() !== 1) monthDay = '02-28';
      if (earlier.start.slice(0, 10) >= `${priorYear}-${monthDay}`) {
        repeated.add(earlier);
        repeated.add(later);
      }
    }
  }
  return repeated;
}

function fullYears(start, end) {
  if (!start || start.slice(0, 10) > end) return null;
  return +end.slice(0, 4) - +start.slice(0, 4) - (end.slice(5, 10) < start.slice(5, 10) ? 1 : 0);
}

function dayDifference(start, end) {
  return (Date.parse(end + 'T00:00Z') - Date.parse(start.slice(0, 10) + 'T00:00Z')) / 86400000;
}

function judgementBucket(date) {
  if (!date) return 'Tanggal kosong/tidak valid';
  const age = dayDifference(date, data.snapshot);
  if (age < 0) return 'Tanggal setelah acuan';
  if (age <= 30) return '≤30 hari';
  if (age <= 90) return '31–90 hari';
  if (age <= 180) return '91–180 hari';
  return age <= 365 ? '181–365 hari' : '>1 tahun';
}

// Findings use MAXIMO fields only, for the KKS listed in the BB, BS and BM sheets.
function qualityIssues() {
  const findings = [];
  const add = (row, kind, note, details = {}) => findings.push({...row, kind, note, ...details});
  for (const unit of data.unitRows) {
    const row = maximo.get(unit.kks);
    if (!row) {
      add({...unit, systems:unit.systems || []}, 'KKS tidak ditemukan', 'KKS tidak ditemukan pada data aset');
      continue;
    }
    const age = fullYears(row.install, data.snapshot);
    const details = {install:row.install, maxAge:age};
    if (!valid.has(row.wellness)) add(row, 'Last Wellness kosong/tidak valid', row.wellness ? 'Last Wellness: ' + row.wellness : 'Last Wellness kosong', details);
    if (age == null) add(row, 'Install Date kosong/tidak valid', row.installRaw || 'Install Date kosong', details);
    if (!row.operation) add(row, 'Status operasi kosong', 'Status operasi kosong', details);
    if (!row.plant) add(row, 'PLTA belum terpetakan', 'Kode unit tidak dikenali', details);
    if (judgementBucket(row.judgement) === 'Tanggal kosong/tidak valid') add(row, 'Tanggal Judgement kosong/tidak valid', 'Last Engineering Judgement kosong', details);
  }
  return findings;
}

// Analytic check against the Matriks Kondisi and equipment lifetime tables. Indicative only.
function matrixFindings() {
  return data.unitRows.map(unit => {
    const row = maximo.get(unit.kks);
    if (!row) return null;
    const ageYears = fullYears(row.install, data.snapshot);
    const check = matrixCheck({description:row.desc, ageYears, spare:unit.spare, wellness:row.wellness});
    return check && {...row, ...check, ageYears};
  }).filter(Boolean);
}
const matrixCaution = kks => {
  const row = maximo.get(kks), unit = sheet.get(kks);
  if (!row || !unit) return null;
  const check = matrixCheck({description:row.desc, ageYears:fullYears(row.install, data.snapshot), spare:unit.spare, wellness:row.wellness});
  return check?.mismatch ? check : null;
};

const judgementBuckets = [
  ['≤30 hari', 'Sudah ditinjau · <1 bulan', 'green'], ['31–90 hari', 'Sudah ditinjau · 1–3 bulan', 'teal'], ['91–180 hari', '3–6 bulan', 'yellow'],
  ['181–365 hari', '6–12 bulan', 'orange'], ['>1 tahun', 'Lebih dari 12 bulan', 'red'],
  ['Tanggal kosong/tidak valid', 'Perlu dilengkapi', ''], ['Tanggal setelah acuan', 'Setelah tanggal data', ''],
];

// Detail Aset card explaining a Matriks Kondisi mismatch and what to check.
function anomalyCard(kks) {
  const check = matrixCaution(kks);
  if (!check) return '';
  const row = maximo.get(kks);
  const {equipment, ageClass, spare, allowed} = check;
  const ages = row.install ? fullYears(row.install, data.snapshot) : null;
  const status = statusLabel(row.wellness);
  const otherSpare = spare === 'Ada' ? 'Tidak Ada' : 'Ada';
  const fitsWith = conditions.filter(([code]) => matrixOutcome(ageClass, code, otherSpare) === row.wellness).map(([, name]) => name);
  const outcome = (code, sp) => statusLabel(matrixOutcome(ageClass, code, sp));
  const rows = conditions.map(([code, name]) => `<tr><td>${name}</td><td>${badge(matrixOutcome(ageClass, code, spare))}</td></tr>`).join('');
  return `<section class="panel anomaly-card"><div class="panel-head"><div><h2>Indikasi Anomali</h2>
      <p>Hasil analitik dashboard, dapat berbeda dengan kondisi aktual. Keputusan status tetap melalui diskusi lintas divisi.</p></div>
      <span class="pill orange">Perlu investigasi</span></div>
    <div class="anomaly-grid">
      <div><h3>Ketidaksesuaian</h3>
        <p>${e(equipment.label)} berumur <strong>${n(ages)} tahun</strong>, termasuk <strong>${e(ageClassLabel[ageClass])}</strong>
          (Tua ${n(equipment.tua)}–${n(equipment.sangatTua)} tahun, Sangat Tua &gt;${n(equipment.sangatTua)} tahun), dengan spare part <strong>${e(spare)}</strong>.
          Menurut Matriks Kondisi, kombinasi ini hanya menghasilkan <strong>${e(allowed.map(statusLabel).join(' atau '))}</strong>,
          sedangkan Last Wellness saat ini ${badge(row.wellness)}.</p>
        <table class="mini"><thead><tr><th>Jika Kondisi Teknis</th><th>Asset Wellness</th></tr></thead><tbody>${rows}</tbody></table>
      </div>
      <div><h3>Tindak lanjut pengecekan</h3><ol class="checks">
        <li><strong>Kondisi Teknis</strong> · tetapkan dalam diskusi lintas divisi: ${conditions.map(([code, name]) => `${name} → ${e(outcome(code, spare))}`).join(', ')}.</li>
        <li><strong>Ketersediaan spare part</strong> · data diambil dari KK Asset Wellness, konfirmasi ke bagian pengadaan/gudang.
          ${fitsWith.length ? `Jika spare part ternyata <strong>${otherSpare}</strong>, status ${e(status)} sesuai matriks untuk kondisi ${e(fitsWith.join(' atau '))}.` : `Status ${e(status)} juga tidak sesuai bila spare part ${otherSpare}.`}</li>
        <li><strong>Install Date</strong> · tercatat ${day(row.install)} di MAXIMO. Pastikan tidak ada penggantian peralatan yang belum diperbarui, karena umur menentukan kategori ${e(ageClassLabel[ageClass])}.</li>
      </ol></div>
    </div></section>`;
}

function cautionPanel() {
  const checked = matrixFindings().filter(row => match(row));
  const flagged = checked.filter(row => row.mismatch);
  const count = key => checked.filter(row => row.ageClass === key).length;
  const label = list => list.map(statusLabel).join(' / ');
  return `<section class="panel caution-panel"><div class="panel-head"><div><h2>Perhatian · Indikasi Anomali Asset Wellness</h2>
      <p>${n(flagged.length)} aset dengan Last Wellness yang tidak sesuai Matriks Kondisi · ${n(checked.length)} aset cocok dengan tabel justifikasi umur
      (${n(count('ST'))} Sangat Tua · ${n(count('T'))} Tua · ${n(count('M'))} Muda)</p></div></div>
    <p class="caution-note">Hasil analitik dashboard, dapat berbeda dengan kondisi aktual. Lanjutkan investigasi bersama tim terkait.
      Kondisi Teknis ditetapkan melalui diskusi lintas divisi. Ketersediaan spare part diambil dari KK Asset Wellness dan perlu dikonfirmasi pada diskusi.</p>
    ${flagged.length ? table('caution-rows', ['KKS', 'PLTA / Unit', 'Deskripsi', 'Peralatan', 'Umur (tahun)', 'Kategori umur', 'Spare part', 'Last Wellness', 'Sesuai matriks'],
      flagged.map(row => [kksLink(row.kks), e(locationLabel(row)), e(row.desc) || '—', e(row.equipment.label), n(row.ageYears),
        e(ageClassLabel[row.ageClass]), e(row.spare) + '*', badge(row.wellness), e(label(row.allowed))])) : empty('Tidak ada indikasi anomali dalam filter.')}
  </section>`;
}

function quality() {
  const filtered = issues.filter(row => match(row));
  const scoped = [...sheet.values()].map(row => ({...row, ...(maximo.get(row.kks) || {})})).filter(row => match(row));
  const groupedJudgement = group(scoped, row => judgementBucket(row.judgement));
  const chosen = (drill.bucket ? groupedJudgement.get(drill.bucket) || [] : [])
    .sort((a, b) => (a.judgement || '9').localeCompare(b.judgement || '9'));
  const ages = scoped.filter(row => row.judgement && dayDifference(row.judgement, data.snapshot) >= 0)
    .map(row => dayDifference(row.judgement, data.snapshot)).sort((a, b) => a - b);
  const median = ages.length ? ages[Math.floor((ages.length - 1) / 2)] : null;
  const oldest = ages.at(-1) ?? null;
  const locations = [...plants, 'Belum terpetakan'];
  const locationKey = row => row.plant || 'Belum terpetakan';
  const kinds = [...group(filtered, row => row.kind)].sort((a, b) => b[1].length - a[1].length || a[0].localeCompare(b[0]));
  const relevant = filtered.filter(row => (!drill.plant || locationKey(row) === drill.plant) && (!drill.kind || row.kind === drill.kind));
  const pickBucket = bucket => showDrill(drill.bucket === bucket ? {} : {bucket}, 'judgement-rows');
  return `<section class="panel judgement-focus"><div class="panel-head"><div><h2>Usia Last Engineering Judgement</h2>
      <p>${n(scoped.length)} aset · tanggal acuan ${day(data.snapshot)} · median ${median == null ? '—' : n(median) + ' hari'} · tertua ${oldest == null ? '—' : n(oldest) + ' hari'}</p></div></div>
    <div class="metrics judgement-metrics">${judgementBuckets.map(([bucket, note, color]) =>
      metric(bucket, n(groupedJudgement.get(bucket)?.length || 0),
        `${note} · ${scoped.length ? percentage.format((groupedJudgement.get(bucket)?.length || 0) / scoped.length) : '0%'}${drill.bucket === bucket ? ' · dipilih' : ''}`,
        color, () => pickBucket(bucket))).join('')}</div>
    ${horizontal(judgementBuckets.map(([bucket, , color]) => ({label:bucket, value:groupedJudgement.get(bucket)?.length || 0, color, click:() => pickBucket(bucket)})))}
  </section>`
    + (drill.bucket ? panel('Rincian Usia Judgement', table('judgement-rows', ['KKS','PLTA / Unit','Deskripsi','Last Wellness','Tanggal Judgement','Usia (hari)'],
      chosen.map(row => [kksLink(row.kks), e(locationLabel(row)), e(row.desc) || '—', wellnessField(row, maximo.get(row.kks) || row), day(row.judgement), n(row.judgement ? dayDifference(row.judgement, data.snapshot) : null)])),
      e(drill.bucket) + ' · tanggal Judgement terlama dahulu', `<button ${act(() => showDrill({}))}>Tutup rincian</button>`) : '')
    + cautionPanel()
    + agePanel()
    + `<div class="metrics">${locations.map(plant => metric(plant, n(filtered.filter(row => locationKey(row) === plant).length), 'Temuan dalam filter', '', () => showDrill({plant}, 'quality-rows'))).join('')}</div>`
    + panel('Jenis Temuan', kinds.length ? horizontal(kinds.map(([kind, rows]) => ({label:kind, value:rows.length, click:() => showDrill({kind}, 'quality-rows')})))
      : empty('Tidak ada temuan.'), 'Satu KKS dapat memiliki lebih dari satu temuan.')
    + panel('Rincian Temuan', table('quality-rows',
      ['Temuan','PLTA / Unit','KKS','Catatan','Install Date','Usia dari Install Date (tahun)'],
      relevant.map(row => [e(row.kind), e(locationLabel(row)), kksLink(row.kks), e(row.note), day(row.install), n(row.maxAge)])),
      e(drill.kind || drill.plant || ('Tanggal acuan · ' + day(data.snapshot))),
      drill.kind || drill.plant ? `<button ${act(() => showDrill({}, 'quality-rows'))}>Hapus pilihan</button>` : '');
}

function detailPage() {
  if (!asset) {
    const keys = [...new Set([...maximo.keys(), ...sheet.keys(), ...foByKey.keys(), ...srByKey.keys(), ...woByKey.keys()])].filter(Boolean);
    const rows = keys.map(kks => maximo.get(kks) || sheet.get(kks) || foByKey.get(kks)?.[0] || srByKey.get(kks)?.[0] || woByKey.get(kks)?.[0]).filter(row => match(row));
    return panel('Pilih aset', table('asset-search', ['KKS','PLTA / Unit','Deskripsi','Last Wellness'],
      rows.map(row => [kksLink(row.kks), e(locationLabel(row)), e(row.desc) || '—', wellnessField(row, maximo.get(row.kks))])),
      'Cari KKS atau deskripsi, lalu pilih KKS untuk membuka kronologi.');
  }
  const official = maximo.get(asset);
  const unit = sheet.get(asset);
  const fo = foByKey.get(asset) || [];
  const sr = [...(srByKey.get(asset) || [])].sort((a, b) => b.date.localeCompare(a.date));
  const wo = [...(woByKey.get(asset) || [])].filter(woKind).sort((a, b) => b.date.localeCompare(a.date));
  const judgement = unit ? official?.judgement : '';
  const row = official || unit || fo[0] || sr[0] || wo[0];
  if (!row) return panel('KKS tidak ditemukan', empty(asset), '', '<a class="kks" href="#detail">Cari aset lain</a>');
  const identity = [
    ['PLTA / Unit', e(locationLabel(row))], ['Last Wellness', wellnessField(row, official)],
    ['Status operasi', e(official?.operation) || '—'],
    ['Last ACR', fmtAcr(official?.maxAcr) + (unit?.top ? ' <span class="pill orange">Top 30%</span>' : '')],
    ['Last MPI', fmtAcr(official?.mpi) + (unit?.topMpi ? ' <span class="pill orange">Top 10%</span>' : '')],
    ['Last Engineering Judgement', unit ? time(judgement) : 'Di luar cakupan Judgement'], ['Rekomendasi Program', e(official?.program) || '—'],
    ['Last WO', e(official?.lastWO) || '—'], ['WO Engineering Judgement', unit ? e([official?.judgementWO, official?.judgementWOStatus].filter(Boolean).join(' · ')) || '—' : '—'],
    ['Umur Operasi', (e(unit?.operatingAge) || '—') + ageCategoryNote(unit, true)],
    ['Tindak Lanjut', list(unit?.points)],
  ];
  const newer = r => {
    if (!r.start || !judgement) return false;
    if (r.start.slice(0, 10) === judgement.slice(0, 10) && (!judgement.includes('T') || judgement.endsWith('T00:00:00'))) return false;
    return r.start > judgement;
  };
  const timeline = [
    ...fo.map(r => ({date:r.start, kind:'FO', desc:e(r.desc), detail:r.mwh == null ? '—' : n(r.mwh) + ' MWh', highlight:newer(r)})),
    ...sr.map(r => ({date:r.date, kind:'SR', desc:e([r.id,r.desc].filter(Boolean).join(' · ')), detail:e([r.status, r.wo ? 'WO ' + r.wo : '', r.woStatus].filter(Boolean).join(' · '))})),
    ...wo.map(r => ({date:r.date, kind:'WO', desc:e([r.id,r.desc].filter(Boolean).join(' · ')), detail:e([r.type, r.status].filter(Boolean).join(' · '))})),
  ];
  if (judgement) timeline.push({date:judgement, kind:'Engineering Judgement', desc:e(official.program) || '—', detail:e(official.judgementWO) || '—'});
  timeline.sort((a, b) => b.date.localeCompare(a.date));
  return panel(e(asset), `<dl class="details">${identity.map(([label, value]) => `<div><dt>${label}</dt><dd>${value}</dd></div>`).join('')}</dl>`,
    e(row.desc) || '—', '<a class="kks" href="#detail">Cari aset lain</a>')
    + anomalyCard(asset)
    + ageCard(asset)
    + panel('Kronologi Aset', table('timeline', ['Tanggal','Kejadian','Uraian','Rincian'], timeline.map(item => {
      const cells = [time(item.date), item.kind + (item.highlight ? '<br><span class="pill orange">FO setelah Judgement</span>' : ''), item.desc, item.detail];
      cells.highlight = item.highlight;
      return cells;
    }), {className:'timeline'}),
    data.fo.length || data.sr.length ? 'SR dan WO ditampilkan sebagai riwayat aset berdasarkan KKS. Hubungan dengan FO tertentu memerlukan bukti tanggal dan uraian.' : 'WO ditampilkan sebagai riwayat aset berdasarkan KKS.')
    // Data without OEE or SR sheets (Database for Dashboard Asset Wellness) has no FO or SR history to show.
    + (data.fo.length || data.sr.length ? `<div class="grid">${panel('Riwayat FO', table('asset-fo', foHeaders, fo.map(foCells)))}${panel('Riwayat SR & WO', table('asset-sr', srHeaders, sr.map(srCells)), 'Diurutkan dari tanggal pelaporan terbaru.')}</div>` : '')
    + panel('Riwayat WO', table('asset-wo', woHeaders, wo.map(woCells)), 'WO EM, CM, dan CD yang uraiannya menyebut tipenya · diurutkan dari tanggal laporan terbaru.');
}

function historyPreview() {
  const baseline = data.unitRows.filter(row => valid.has(row.summaryWell));
  const actual = new Map(baseline.map(row => [row.kks, row.summaryWell]));
  const simulate = (states, changes) => {
    const result = new Map(states);
    const offsets = new Map();
    for (const [from, to, count] of changes) {
      const offset = offsets.get(from) || 0;
      const candidates = baseline.filter(row => states.get(row.kks) === from).slice(offset, offset + count);
      for (const row of candidates) result.set(row.kks, to);
      offsets.set(from, offset + count);
    }
    return result;
  };
  const second = simulate(actual, [['MERAH','KUNING',3], ['KUNING','MERAH',1], ['KUNING','HIJAU',2], ['HIJAU','KUNING',3]]);
  const third = simulate(second, [['MERAH','KUNING',2], ['KUNING','HIJAU',4], ['HIJAU','MERAH',1]]);
  const snapshots = [
    {date:data.snapshot, label:day(data.snapshot) + ' · Aktual', states:actual},
    {date:'2026-12-09', label:'9 Des 2026 · Dummy', states:second},
    {date:'2026-12-16', label:'16 Des 2026 · Dummy', states:third},
  ];
  const first = snapshots.find(item => item.date === previewFrom) || snapshots[0];
  const last = snapshots.find(item => item.date === previewTo) || snapshots[2];
  const options = snapshots.map(item => [item.date, item.label]);
  const controls = `<label class="control">Tanggal A<select id="preview-from">${selectOptions(options,first.date)}</select></label>
    <label class="control">Tanggal B<select id="preview-to">${selectOptions(options,last.date)}</select></label>
    <a class="kks" href="#history">Keluar dari pratinjau</a>`;
  const ordered = first.date < last.date;
  const rows = baseline.filter(row => match(row));
  const moved = rows.filter(row => first.states.get(row.kks) !== last.states.get(row.kks));
  const grid = statuses.map(([key, label, color]) => {
    const before = rows.filter(row => first.states.get(row.kks) === key).length;
    const after = rows.filter(row => last.states.get(row.kks) === key).length;
    const delta = after - before;
    return `<article class="chart-group"><h3>${label} · ${delta > 0 ? '+' : ''}${n(delta)}</h3>
      ${horizontal([{label:first.label, value:before, color}, {label:last.label, value:after, color}],
        {max:Math.max(1, before, after)})}</article>`;
  }).join('');
  const transitions = [...group(moved, row => statusLabel(first.states.get(row.kks)) + ' → ' + statusLabel(last.states.get(row.kks)))]
    .map(([label, assets]) => ({label, value:assets.length}));
  const changedRows = moved.map((row, index) => [
    n(index + 1), e(row.kks), e(row.desc || '—'), badge(first.states.get(row.kks)), badge(last.states.get(row.kks)),
  ]);
  const header = `<p class="notice"><strong>SIMULASI · DATA DUMMY</strong> — Pratinjau sementara untuk menilai grafik.</p>`
    + `<div class="metrics">${metric('Total Aset', n(baseline.length), 'KKS di setiap snapshot')}</div>`
    + panel('Perbandingan Riwayat Wellness',
      ordered ? `<div class="chart-groups">${grid}</div>` : empty('Pilih Tanggal A yang lebih awal daripada Tanggal B.'),
      'Grafik dan tabel mengikuti dua tanggal yang dipilih.', controls
      + (ordered ? reportButtons(() => ({periods:[first.label, last.label], keys:rows.map(row => row.kks),
        states:[kks => first.states.get(kks), kks => last.states.get(kks)],
        subtitle:`UBP Bukittinggi · ${first.label} vs ${last.label}${filterNote()}`})) : ''));
  if (!ordered) return header;
  return header + panel('Perpindahan Status · simulasi', horizontal(transitions),
      `${n(moved.length)} aset berubah · ${n(rows.length - moved.length)} aset tetap · ${n(rows.length)} aset dalam filter`)
    + panel('Daftar Aset yang Berubah Status', table('history-preview-changes',
      ['Nomor', 'KKS Number', 'Deskripsi Aset', `Wellness ${first.label}`, `Wellness ${last.label}`], changedRows, {copyable:true}),
      'Status pada snapshot berlabel Dummy merupakan simulasi.',
      changesButton([first.label, last.label], moved.map(row => row.kks), `UBP Bukittinggi${filterNote()}`));
}

function historyPage() {
  if (location.hash === '#history/preview') return historyPreview();
  const history = data.history;
  const historyKeys = new Set(history.flatMap(snapshot => Object.keys(snapshot.states)));
  const keys = new Set([...historyKeys].filter(kks => {
    const row = maximo.get(kks) || sheet.get(kks);
    return row ? match(row) : match({kks});
  }));
  const labels = history.map(snapshot => [snapshot.date, day(snapshot.date)]);
  const current = history.at(-1);
  const counts = history.map(snapshot => {
    const totals = Object.fromEntries(statuses.map(([key]) => [key, 0]));
    for (const [kks, status] of Object.entries(snapshot.states)) {
      if (keys.has(kks)) totals[status]++;
    }
    return {...snapshot, totals};
  });
  const latest = counts.at(-1);
  const cards = `<div class="metrics">${statuses.map(([key, label, color]) => metric(label, n(latest.totals[key]), day(current.date), color,
    () => showDrill({date:current.date, status:key}, 'history-rows'))).join('')}</div>`;
  const picked = history.find(snapshot => snapshot.date === drill.date);
  const listRows = picked ? [...keys].filter(kks => picked.states[kks] === drill.status).map(kks =>
    [kksLink(kks), e(locationLabel(maximo.get(kks) || sheet.get(kks) || {})), badge(drill.status)]) : [];
  const selectedList = picked ? panel('Aset pada Snapshot', table('history-rows', ['KKS','PLTA / Unit saat ini','Status'],listRows),
    `${statusLabel(drill.status)} · ${day(picked.date)}`) : '';
  if (history.length < 2) {
    return cards + panel('Distribusi Snapshot Terakhir', horizontal(statuses.map(([key,label,color]) => ({
      label,color,value:latest.totals[key],click:() => showDrill({date:current.date,status:key},'history-rows'),
    }))), 'Tren perubahan memerlukan minimal dua snapshot bertanggal.',
    '<a class="kks" href="#history/preview">Pratinjau perbandingan</a>' + reportButtons(() => ({periods:[day(current.date)], keys:[...keys],
      states:[kks => current.states[kks]], subtitle:`UBP Bukittinggi · ${day(current.date)}${filterNote()}`}))) + selectedList;
  }
  const previous = history.find(snapshot => snapshot.date === historyFrom) || history.at(-2);
  const next = history.find(snapshot => snapshot.date === historyTo) || current;
  const ordered = previous.date < next.date;
  const pair = counts.filter(snapshot => snapshot.date === previous.date || snapshot.date === next.date);
  const max = Math.max(1, ...pair.flatMap(snapshot => Object.values(snapshot.totals)));
  const graph = pair.map(snapshot => `<div class="chart-group"><h3>${day(snapshot.date)}</h3>
    ${horizontal(statuses.map(([key,label,color]) => ({label,color,value:snapshot.totals[key],
      click:() => showDrill({date:snapshot.date,status:key},'history-rows')})), {max})}</div>`).join('');
  const transitions = ordered ? [...keys].filter(kks => previous.states[kks] && next.states[kks] && previous.states[kks] !== next.states[kks]) : [];
  const rows = transitions.map((kks, index) => [
    n(index + 1), kksLink(kks), e(maximo.get(kks)?.desc || sheet.get(kks)?.desc || '—'),
    badge(previous.states[kks]), badge(next.states[kks]),
  ]);
  const controls = `<label class="control">Tanggal A<select id="history-from">${selectOptions(labels,previous.date)}</select></label>
  <label class="control">Tanggal B<select id="history-to">${selectOptions(labels,next.date)}</select></label>`;
  const headers = ['Nomor','KKS Number','Deskripsi Aset',`Wellness ${day(previous.date)}`,`Wellness ${day(next.date)}`];
  return cards + panel('Perbandingan Status Wellness',
    ordered ? `<div class="chart-groups">${graph}</div>` : empty('Pilih Tanggal A yang lebih awal daripada Tanggal B.'),
    'Grafik dan tabel mengikuti dua tanggal yang dipilih.', controls
      + (ordered ? reportButtons(() => ({periods:[day(previous.date), day(next.date)], keys:[...keys],
        states:[kks => previous.states[kks], kks => next.states[kks]],
        subtitle:`UBP Bukittinggi · ${day(previous.date)} vs ${day(next.date)}${filterNote()}`})) : ''))
    + selectedList
    + (ordered ? panel('Daftar Aset yang Berubah Status', table('history-diff', headers, rows, {copyable:true}),
      'KKS harus memiliki status valid pada kedua tanggal.',
      changesButton([day(previous.date), day(next.date)], transitions, `UBP Bukittinggi${filterNote()}`, next.date)) : '');
}

const renderers = {summary, priority, quality, detail:detailPage, history:historyPage};

function renderContent() {
  if (!data) return;
  actions = [];
  $('#content').innerHTML = `<p class="notice">${e(activeFilterText())}</p>` + renderers[page]();
  // In Detail, a matching search result can also be opened directly with Enter.
  if (page === 'detail' && $('#keys')) {
    const search = filters.search.trim().toUpperCase();
    $('#keys').innerHTML = search ? [...maximo.keys()].filter(kks => kks.startsWith(search)).slice(0, 12)
      .map(kks => `<option value="${e(kks)}"></option>`).join('') : '';
  }
}

function route() {
  const [requested, key] = location.hash.slice(1).split('/');
  if (externalPages.has(requested)) return;
  page = Object.hasOwn(pages, requested) ? requested : 'summary';
  try {
    asset = page === 'detail' && key ? decodeURIComponent(key).toUpperCase() : '';
  } catch {
    asset = '';
  }
  drill = {};
  pagesOfTables.clear();
  renderFilters();
  renderContent();
  window.scrollTo(0, 0);
}

function updateFilter(control) {
  const id = control.dataset.filter;
  filters[id] = control.value;
  if (id === 'plant') filters.unit = '';
  if (id !== 'sort') drill = {};
  pagesOfTables.clear();
  if (id === 'plant' || id === 'unit') renderFilters();
  if (page === 'detail' && asset && id === 'search') {
    location.hash = 'detail';
    return;
  }
  renderContent();
}

export function mountDashboard(result, {external = [], canConfirm: allowed = false} = {}) {
  externalPages = new Set(external);
  canConfirm = allowed;
  ageChecks = null;
  ageChecksState = 'idle';
  const controller = new AbortController();
  const register = (target, type, listener) => target.addEventListener(type, listener, {signal:controller.signal});
register($('#filters'), 'input', event => {
  if (event.target.id === 'search') updateFilter(event.target);
});
register(document, 'change', event => {
  const control = event.target;
  if (control.dataset.filter && control.id !== 'search') updateFilter(control);
  if (control.dataset.foDetail) {
    const key = control.dataset.foDetail;
    foDetail[key] = control.value;
    if (key === 'plant') foDetail.machine = '';
    pagesOfTables.delete('fo-rows');
    renderContent();
    document.querySelector(`[data-fo-detail="${key}"]`)?.focus();
  }
  if (control.id === 'grouping') {
    grouping = control.value;
    showDrill({});
  }
  if (control.id === 'preview-from' || control.id === 'preview-to') {
    if (control.id === 'preview-from') previewFrom = control.value;
    else previewTo = control.value;
    showDrill({});
    document.getElementById(control.id)?.focus();
  }
  if (control.id === 'history-from' || control.id === 'history-to') {
    if (control.id === 'history-from') historyFrom = control.value;
    else historyTo = control.value;
    showDrill({});
    document.getElementById(control.id)?.focus();
  }
});
register(document, 'keydown', event => {
  if (event.target.id === 'search' && event.key === 'Enter' && page === 'detail') {
    const key = filters.search.replace(/\s/g, '').toUpperCase();
    if (maximo.has(key) || sheet.has(key) || foByKey.has(key) || srByKey.has(key) || woByKey.has(key)) location.hash = 'detail/' + encodeURIComponent(key);
  }
});
register(document, 'click', event => {
  const action = event.target.closest('[data-action]');
  if (action) actions[Number(action.dataset.action)]?.();
  if (event.target.id === 'reset') {
    for (const key of Object.keys(filters)) filters[key] = '';
    foDetail.plant = foDetail.machine = '';
    drill = {};
    pagesOfTables.clear();
    renderFilters();
    renderContent();
  }
});
register(window, 'hashchange', route);
  data = result;
  maximo = byKey(data.maximo);
  sheet = byKey(data.unitRows);
  foByKey = group(data.fo, row => row.kks);
  repeatFO = repeatedFO(data.fo);
  srByKey = group(data.sr, row => row.kks);
  woByKey = group(data.wo || [], row => row.kks);
  issues = qualityIssues();
  route();
  return () => controller.abort();
}
