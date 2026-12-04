import {download} from './api.js';

export const pages = {
  summary: ['Ringkasan', 'Jumlah aset menurut Last Wellness di kolom N sheet BS, BM, dan BB.', '◫'],
  priority: ['Prioritas Tinjauan', 'Tindak lanjut dari sheet unit, diurutkan berdasarkan nilai ACR terbesar.', '≡'],
  fo: ['Tren FO & Energi Losses', 'Tren bulanan kejadian Forced Outage dan kontribusi losses per aset, PLTA, atau mesin.', '▥'],
  sr: ['Analisis SR & WO', 'Riwayat Service Request, pengulangan per aset, dan status Work Order.', '▤'],
  quality: ['Kualitas Data', 'Ketidaksesuaian antar-sumber dan usia penilaian Engineering.', '◇'],
  detail: ['Detail Aset', 'Telusuri satu KKS dan kronologi kejadian yang tercatat untuk aset tersebut.', '⌕'],
  history: ['Riwayat Wellness', 'Distribusi dan perpindahan status Last Wellness antar-snapshot workbook.', '◷'],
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
const fmtAcr = value => value == null ? '—' : decimal.format(value);
const kksLink = kks => kks ? `<a class="kks" href="#detail/${encodeURIComponent(kks)}">${e(kks)}</a>` : '—';
const locationLabel = row => `${row.plant || 'PLTA tidak diketahui'} · ${row.unit || 'Unit tidak diketahui'}`;
const ageWording = point => point.replace(/(Selisih umur \d+ tahun)(?! dengan KK Asset Wellness)/gi, '$1 dengan KK Asset Wellness');
const list = points => points?.length ? `<ul>${points.map(point => `<li>${e(ageWording(point))}</li>`).join('')}</ul>` : '—';
const empty = (message = 'Tidak ada hasil untuk filter ini.') => `<p class="empty">${e(message)}</p>`;

let data, maximo, sheet, foByKey, srByKey, issues;
let page = 'summary';
let asset = '';
const filters = {plant:'', unit:'', system:'', search:'', from:'', to:''};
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
    && (!filters.system || (row.systems || [row.system]).includes(filters.system))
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
  const eventPage = page === 'fo' || page === 'sr';
  const rows = page === 'fo' ? data.fo : page === 'sr' ? data.sr : [...data.maximo, ...data.unitRows, ...data.fo, ...data.sr];
  const scoped = rows.filter(row => !filters.plant || row.plant === filters.plant);
  const units = [...new Set(scoped.map(row => row.unit).filter(Boolean))].sort();
  const systems = [...new Set(scoped.filter(row => !filters.unit || row.unit === filters.unit)
    .flatMap(row => row.systems || [row.system]).filter(Boolean))].sort((a, b) => a.localeCompare(b, 'id'));
  if (!units.includes(filters.unit)) filters.unit = '';
  // Retain a system selected on another page so the user can see and clear it.
  if (filters.system && !systems.includes(filters.system)) systems.unshift(filters.system);
  const selection = (id, label, values) => `<label>${label}<select data-filter="${id}">${selectOptions([['', 'Semua'], ...values.map(value => [value, value])], filters[id])}</select></label>`;
  $('#filters').innerHTML = `<div class="filters">
    ${selection('plant', 'PLTA', plants)}
    ${selection('unit', 'Unit', units)}
    ${selection('system', 'Sistem', systems)}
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

function monthSeries(months, value, covered, click, color) {
  if (!months.length) return empty('Tidak ada bulan dalam periode terpilih.');
  const max = Math.max(1, ...months.map(value));
  return `<div class="months">${months.map(month => {
    const label = monthDate.format(new Date(month + '-01T00:00Z'));
    const inReport = covered.has(month);
    const total = value(month);
    const amount = n(total);
    return `<button class="month ${inReport ? '' : 'uncovered'} bar-${color}" ${inReport ? act(() => click(month)) : 'disabled'}
      aria-label="${e(label)} · ${inReport ? amount : 'Belum tercakup'}">
      <strong>${inReport ? amount : '—'}</strong><span class="track" aria-hidden="true"><span class="fill" style="--width:${inReport ? Math.max(0, total / max * 100) : 0}%"></span></span>
      <span>${e(label)}</span></button>`;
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
  const active = [filters.plant, filters.unit, filters.system, filters.search.trim()];
  if (page === 'fo' || page === 'sr') {
    if (filters.from) active.push('Dari ' + day(filters.from));
    if (filters.to) active.push('Sampai ' + day(filters.to));
  }
  return 'Filter aktif · ' + (active.filter(Boolean).join(' / ') || 'Semua data');
}

const priorityHeaders = ['PLTA / Unit', 'KKS', 'Deskripsi Aset', 'Last Wellness MAXIMO', 'ACR Sheet Unit', 'Tindak Lanjut'];
const priorityCells = row => [e(locationLabel(row)), kksLink(row.kks), `<a class="asset-name" href="#detail/${encodeURIComponent(row.kks)}">${e(row.desc) || 'Detail aset'}</a>`, badge(row.wellness),
  fmtAcr(row.sheetAcr) + (row.top ? '<br><span class="pill orange">Top 30%</span>' : ''), list(row.points)];

function summary() {
  const rows = data.unitRows.filter(row => isAsset(row) && match(row)).map(row => ({
    ...row,
    wellness: row.summaryWell,
    operation: maximo.get(row.kks)?.operation,
  }));
  const total = rows.filter(row => valid.has(row.wellness)).length;
  const withoutStatus = data.maximo.filter(row => match(row) && !valid.has(row.wellness) && isAsset(row));
  const count = key => rows.filter(row => row.wellness === key).length;
  const set = (wellness, plant = '') => showDrill({wellness, plant}, 'wellness-rows');
  const selected = drill.wellness === 'invalid' && !withoutStatus.length ? '' : drill.wellness;
  const detailRows = (selected === 'invalid' ? withoutStatus : rows).filter(row => (!drill.plant || row.plant === drill.plant)
    && (selected === 'invalid' ? !valid.has(row.wellness) : selected === 'valid' ? valid.has(row.wellness) : row.wellness === selected));
  const groups = plants.map(plant => [plant, statuses.map(([key,label,color]) => ({
    label, color, value: rows.filter(row => row.plant === plant && row.wellness === key).length,
    click: () => set(key, plant),
  }))]);
  const max = Math.max(1, ...groups.flatMap(([,items]) => items.map(item => item.value)));
  const preview = data.priority.filter(row => match(row)).slice(0, 5);
  return `<div class="metrics">
    ${statuses.map(([key,label,color]) => metric(label, n(count(key)), total ? percentage.format(count(key) / total) + ' dari status valid' : 'Penyebut 0', color, () => set(key))).join('')}
    ${metric('Total status valid', n(total), 'Kolom N · BS, BM, BB', '', () => set('valid'))}
    ${withoutStatus.length ? metric('Tanpa status valid', n(withoutStatus.length), 'MAXIMO · Level ASSET', '', () => set('invalid')) : ''}
  </div>`
    + panel('Distribusi Wellness per PLTA', `<div class="chart-groups">${groups.map(([plant, items]) =>
      `<div class="chart-group"><h3>${plant}</h3>${horizontal(items, {max})}</div>`).join('')}</div>`,
    'Skala batang sama untuk semua PLTA. Pilih status atau batang untuk melihat daftar aset.')
    + (selected ? panel(selected === 'invalid' ? 'Rincian Wellness MAXIMO' : 'Rincian Wellness Sheet Unit', table('wellness-rows', ['KKS','PLTA / Unit','Deskripsi','Last Wellness','Status operasi'],
      detailRows.map(r => [kksLink(r.kks), e(locationLabel(r)), e(r.desc), badge(r.wellness), e(r.operation) || '—'])),
    e((drill.plant ? drill.plant + ' · ' : '') + (selected === 'valid' ? 'Status valid' : statusLabel(selected))),
    `<button ${act(() => showDrill({}))}>Tutup rincian</button>`) : '')
    + panel('Pratinjau Prioritas Tinjauan', table('priority-preview', priorityHeaders, preview.map(priorityCells), {className:'priority-table', exportable:false}),
    'Lima aset teratas dari hasil yang sedang difilter.', '<a class="kks" href="#priority">Buka Prioritas Tinjauan</a>');
}

function priority() {
  const rows = data.priority.filter(row => match(row));
  const top = rows.filter(row => row.top).length;
  return `<div class="metrics">${metric('Aset memenuhi kriteria', n(rows.length), 'Dalam filter aktif')}
    ${metric('Top 30% ACR', n(top), 'Dalam filter aktif', 'orange')}
    ${metric('Di luar Top 30%', n(rows.length - top), 'Dalam filter aktif')}</div>`
    + panel('Daftar Prioritas Tinjauan', table('priority-rows', priorityHeaders, rows.map(priorityCells), {className:'priority-table'}),
    `Batas gabungan ${fmtAcr(data.cutoff)} · ${n(data.topCount)} dari ${n(data.size)} aset memiliki ACR pada atau di atas batas. Kelompok tetap saat difilter.`)
    + `<p class="notice">Kriteria kolom T mencakup riwayat FO atau minimal 3 poin yang dipisahkan tanda |.</p>`;
}

const foHeaders = ['Mulai', 'Berakhir', 'PLTA / Unit', 'KKS', 'Sistem', 'Uraian FO', 'Losses (MWh)', 'Action plan', 'Peringatan'];
const foCells = row => [time(row.start), time(row.end), e(locationLabel(row)), kksLink(row.kks), e(row.system) || '—',
  e(row.desc) || '—', n(row.mwh), e(row.action) || '—',
  repeatFO.has(row) ? '<span class="pill orange">FO berulang ≤1 tahun</span>' : '—'];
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

function foPage() {
  const filtered = data.fo.filter(row => match(row) && inRange(row.start));
  const byMonth = group(filtered, row => row.start.slice(0, 7));
  const observed = data.observedMonths;
  const covered = new Set(observed);
  const months = eventMonths(observed, data.snapshot.slice(0, 7));
  const selectMonth = month => showDrill({month}, 'fo-rows');
  const key = row => {
    if (grouping === 'plant') return row.plant ? 'PLTA ' + row.plant : 'PLTA tidak diketahui';
    if (grouping === 'machine') return locationLabel(row);
    return row.kks || 'KKS kosong';
  };
  const sorted = [...group(filtered, key)].map(([id, entries]) => ({id, value:losses(entries)}))
    .sort((a, b) => b.value - a.value || a.id.localeCompare(b.id));
  const total = losses(filtered);
  let running = 0;
  const pareto = sorted.map(({id, value}) => {
    running += value;
    return {label:id, value, cumulative: total > 0 ? Math.min(1, Math.max(0, running / total)) : 0,
      click:() => showDrill({pareto:id}, 'fo-rows')};
  });
  const selected = filtered.filter(row => (!drill.month || row.start.startsWith(drill.month))
    && (!drill.pareto || key(row) === drill.pareto));
  const detailPlants = [...new Set(selected.map(row => row.plant).filter(Boolean))].sort();
  if (!detailPlants.includes(foDetail.plant)) foDetail.plant = '';
  const detailMachines = [...new Set(selected.filter(row => !foDetail.plant || row.plant === foDetail.plant)
    .map(locationLabel))].sort();
  if (!detailMachines.includes(foDetail.machine)) foDetail.machine = '';
  const relevant = selected.filter(row => (!foDetail.plant || row.plant === foDetail.plant)
    && (!foDetail.machine || locationLabel(row) === foDetail.machine))
    .sort((a, b) => b.start.localeCompare(a.start));
  const detailControl = (id, label, values) => `<label class="control">${label}<select data-fo-detail="${id}">${selectOptions([['', 'Semua'], ...values.map(value => [value, value])], foDetail[id])}</select></label>`;
  const detailFilters = `<div class="fo-detail-filters">${detailControl('plant', 'PLTA pada rincian', detailPlants)}
    ${detailControl('machine', 'Mesin PLTA pada rincian', detailMachines)}</div>`;
  const affected = new Set(filtered.map(row => row.kks).filter(Boolean)).size;
  const coverage = observed.length ? `${monthDate.format(new Date(observed[0] + '-01T00:00Z'))}–${monthDate.format(new Date(observed.at(-1) + '-01T00:00Z'))}` : 'Tidak tersedia';
  return `<div class="metrics">
    ${metric('Kejadian FO', n(filtered.length), 'Baris OEE berstatus FO', '', () => showDrill({}, 'fo-rows'))}
    ${metric('Energi Losses', n(total), 'MWh', '', () => showDrill({}, 'fo-rows'))}
    ${metric('Aset terdampak', n(affected), 'KKS unik yang tercatat', '', () => showDrill({}, 'fo-rows'))}
  </div>
  <p class="notice">Cakupan teramati OEE · ${coverage}. Nol berarti ada data OEE pada bulan tersebut dan tidak ada FO yang cocok dengan filter. Arsiran menandai bulan tanpa baris OEE bertanggal.</p>
  <div class="grid">
    ${panel('Jumlah FO per bulan', monthSeries(months, m => byMonth.get(m)?.length || 0, covered, selectMonth, 'teal'))}
    ${panel('Energi Losses per bulan', monthSeries(months, m => losses(byMonth.get(m) || []), covered, selectMonth, 'blue'), 'MWh berdasarkan bulan mulai kejadian')}
  </div>`
    + panel('Pareto Energi Losses', horizontal(pareto, {suffix:' MWh', pareto:true}),
      'Batang menunjukkan MWh per kelompok. Titik oranye dan kolom kanan menunjukkan persentase kumulatif.',
      `<label class="control">Kelompokkan menurut<select id="grouping">${selectOptions([['asset','Aset / KKS'],['plant','Per PLTA'],['machine','Per mesin PLTA']],grouping)}</select></label>`)
    + panel('Rincian Kejadian FO', detailFilters + table('fo-rows', foHeaders, relevant.map(foCells)),
      e(drill.month ? 'Bulan ' + drill.month : drill.pareto || 'Seluruh kejadian dalam filter')
      + ' · Terbaru dulu. Peringatan memakai riwayat OEE untuk mesin dan KKS yang sama dalam 1 tahun.',
      drill.month || drill.pareto ? `<button ${act(() => showDrill({}, 'fo-rows'))}>Hapus pilihan grafik</button>` : '', 'fo-events');
}

function srPage() {
  const filtered = data.sr.filter(row => match(row) && inRange(row.date));
  const observed = [...new Set(data.sr.map(row => row.date.slice(0, 7)).filter(Boolean))].sort();
  const months = eventMonths(observed);
  const byMonth = group(filtered, row => row.date.slice(0, 7));
  const perKks = [...group(filtered.filter(row => row.kks), row => row.kks)].map(([kks, entries]) => ({
    kks, row:entries[0], count:new Set(entries.map(item => item.id).filter(Boolean)).size,
  })).filter(item => item.count >= 2).sort((a, b) => b.count - a.count || a.kks.localeCompare(b.kks));
  const select = next => showDrill(next, 'sr-rows');
  const distribution = field => [...group(filtered, row => row[field] || 'Kosong')]
    .map(([label, rows]) => ({label, value:rows.length, click:() => select({field, label})}))
    .sort((a, b) => b.value - a.value || a.label.localeCompare(b.label));
  const relevant = filtered.filter(row => (!drill.month || row.date.startsWith(drill.month))
    && (!drill.kks || row.kks === drill.kks)
    && (!drill.field || (row[drill.field] || 'Kosong') === drill.label));
  return `<div class="metrics">
    ${metric('Service Request', n(filtered.length), 'LIST SR tanpa status CANCEL', '', () => select({}))}
    ${metric('Aset dengan SR berulang', n(perKks.length), 'Minimal 2 nomor SR berbeda', '', () => document.getElementById('repeat-sr')?.scrollIntoView())}
    ${metric('Work Order terkait SR', n(new Set(filtered.map(row => row.wo).filter(Boolean)).size), 'Nomor WO unik', '', () => select({wo:true}))}
  </div>`
    + panel('Tren Bulanan SR', monthSeries(months, m => byMonth.get(m)?.length || 0, new Set(observed), m => select({month:m}), 'teal'),
      'Bulan menggunakan Reported Date. Arsiran menandai bulan tanpa SR bertanggal dalam workbook.')
    + `<div class="grid">${panel('Distribusi Jenis SR', horizontal(distribution('type')))}${panel('Distribusi Status SR', horizontal(distribution('status')))}</div>`
    + panel('Aset dengan SR Berulang', table('repeat-sr', ['KKS','PLTA / Unit','Deskripsi aset','Nomor SR unik'], perKks.map(item => [
      kksLink(item.kks), e(locationLabel(item.row)), e(maximo.get(item.kks)?.desc || sheet.get(item.kks)?.desc) || '—',
      `<button ${act(() => select({kks:item.kks}))}>${n(item.count)} SR</button>`,
    ])), 'Pengulangan dihitung dalam rentang dan filter aktif.')
    + panel('Rincian SR & WO', table('sr-rows', srHeaders, relevant.filter(row => !drill.wo || row.wo).map(srCells)),
      e(drill.kks || drill.month || drill.label || (drill.wo ? 'SR dengan nomor WO' : 'Riwayat SR pada aset. Kecocokan KKS saja tidak menunjukkan kaitan dengan kejadian FO tertentu.')),
      Object.keys(drill).length ? `<button ${act(() => select({}))}>Hapus pilihan</button>` : '');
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
  return age <= 90 ? '31–90 hari' : '>90 hari';
}

function qualityIssues() {
  const findings = data.issues.filter(row => row.kind !== 'Wellness MAXIMO kosong/tidak valid'
    || isAsset(maximo.get(row.kks) || {})).map(row => ({...maximo.get(row.kks), ...row, systems:row.systems || maximo.get(row.kks)?.systems || []}));
  const add = (row, kind, note, details = {}) => findings.push({...row, kind, note, ...details});
  for (const row of data.unitRows) {
    const official = maximo.get(row.kks);
    if (!official) continue;
    if (valid.has(row.sheetWell) && valid.has(official.wellness) && row.sheetWell !== official.wellness) {
      add(row, 'Wellness berbeda', `${statusLabel(row.sheetWell)} di sheet / ${statusLabel(official.wellness)} di MAXIMO`);
    }
    const sheetAge = /^\s*(\d+)\s*(?:tahun)?\s*$/i.exec(row.sheetAge);
    const maxAge = fullYears(official.install, data.snapshot);
    const unitAge = sheetAge ? Number(sheetAge[1]) : null;
    const diff = unitAge != null && maxAge != null ? maxAge - unitAge : null;
    const details = {install:official.install, unitAge, rawUnitAge:row.sheetAge, maxAge, diff};
    if (maxAge == null) {
      add(row, 'Install Date kosong/tidak valid', official.installRaw || 'Install Date kosong', details);
    }
    if (unitAge == null) add(row, 'Umur operasi sheet kosong/tidak valid', row.sheetAge || 'Umur Operasi kosong', details);
    if (diff) add(row, 'Umur operasi berbeda', `Selisih umur ${n(Math.abs(diff))} tahun dengan KK Asset Wellness`, details);
  }
  for (const row of data.maximo) {
    if (row.wellness === 'MERAH' && row.operation.trim().toUpperCase() === 'OPERATING') {
      add(row, 'Merah masih Operating', 'Last Wellness Merah dengan status operasi Operating');
    }
  }
  return findings;
}

function quality() {
  const filtered = issues.filter(row => match(row));
  const scoped = [...sheet.values()].map(row => maximo.get(row.kks) || row).filter(row => match(row));
  const judgements = ['≤30 hari','31–90 hari','>90 hari','Tanggal kosong/tidak valid','Tanggal setelah acuan'];
  const groupedJudgement = group(scoped, row => judgementBucket(row.judgement));
  const chosen = drill.bucket ? groupedJudgement.get(drill.bucket) || [] : [];
  const locations = [...plants, 'Belum terpetakan'];
  const locationKey = row => row.plant || 'Belum terpetakan';
  const kinds = [...group(filtered, row => row.kind)].sort((a, b) => b[1].length - a[1].length || a[0].localeCompare(b[0]));
  const relevant = filtered.filter(row => (!drill.plant || locationKey(row) === drill.plant) && (!drill.kind || row.kind === drill.kind));
  return `<div class="metrics">${locations.map(plant => metric(plant, n(filtered.filter(row => locationKey(row) === plant).length), 'Temuan dalam filter', '', () => showDrill({plant}, 'quality-rows'))).join('')}</div>
  <div class="grid">`
    + panel('Jenis Temuan', horizontal(kinds.map(([kind, rows]) => ({label:kind, value:rows.length, click:() => showDrill({kind}, 'quality-rows')}))),
      'Satu KKS dapat memiliki lebih dari satu temuan.')
    + panel('Usia Last Engineering Judgement', horizontal(judgements.map(bucket => ({label:bucket, value:groupedJudgement.get(bucket)?.length || 0,
      click:() => showDrill({bucket}, 'judgement-rows')}))), 'KKS dari sheet BB, BM, dan BS · Tanggal acuan ' + day(data.snapshot))
    + '</div>'
    + (drill.bucket ? panel('Rincian Usia Judgement', table('judgement-rows', ['KKS','PLTA / Unit','Last Wellness','Tanggal Judgement','Usia (hari)'],
      chosen.map(row => [kksLink(row.kks), e(locationLabel(row)), badge(row.wellness), day(row.judgement), n(row.judgement ? dayDifference(row.judgement, data.snapshot) : null)])),
      e(drill.bucket), `<button ${act(() => showDrill({}))}>Tutup rincian</button>`) : '')
    + panel('Rincian Temuan', table('quality-rows',
      ['Temuan','PLTA / Unit','KKS','Catatan','Install Date','Usia KK Asset Wellness','Usia MAXIMO','Selisih (tahun)'],
      relevant.map(row => [e(row.kind), e(locationLabel(row)), kksLink(row.kks), e(row.note), day(row.install),
        row.unitAge == null ? e(row.rawUnitAge) || '—' : n(row.unitAge), n(row.maxAge), n(row.diff)])),
      e(drill.kind || drill.plant || ('Acuan umur operasi · ' + day(data.snapshot))),
      drill.kind || drill.plant ? `<button ${act(() => showDrill({}, 'quality-rows'))}>Hapus pilihan</button>` : '');
}

function detailPage() {
  if (!asset) {
    const keys = [...new Set([...maximo.keys(), ...sheet.keys(), ...foByKey.keys(), ...srByKey.keys()])].filter(Boolean);
    const rows = keys.map(kks => maximo.get(kks) || sheet.get(kks) || foByKey.get(kks)?.[0] || srByKey.get(kks)?.[0]).filter(row => match(row));
    return panel('Pilih aset', table('asset-search', ['KKS','PLTA / Unit','Deskripsi','Last Wellness MAXIMO'],
      rows.map(row => [kksLink(row.kks), e(locationLabel(row)), e(row.desc) || '—', badge(maximo.get(row.kks)?.wellness)])),
      'Cari KKS atau deskripsi, lalu pilih KKS untuk membuka kronologi.');
  }
  const official = maximo.get(asset);
  const unit = sheet.get(asset);
  const fo = foByKey.get(asset) || [];
  const sr = [...(srByKey.get(asset) || [])].sort((a, b) => b.date.localeCompare(a.date));
  const judgement = unit ? official?.judgement : '';
  const row = official || unit || fo[0] || sr[0];
  if (!row) return panel('KKS tidak ditemukan', empty(asset), '', '<a class="kks" href="#detail">Cari aset lain</a>');
  const identity = [
    ['PLTA / Unit', e(locationLabel(row))], ['Last Wellness MAXIMO', badge(official?.wellness)],
    ['Asset Wellness sheet unit', badge(unit?.sheetWell)], ['Status operasi MAXIMO', e(official?.operation) || '—'],
    ['ACR Sheet Unit', fmtAcr(unit?.sheetAcr)], ['Last ACR MAXIMO', fmtAcr(official?.maxAcr)], ['Last MPI MAXIMO', fmtAcr(official?.mpi)],
    ['Last Engineering Judgement', unit ? time(judgement) : 'Di luar cakupan Judgement'], ['Rekomendasi Program MAXIMO', e(official?.program) || '—'],
    ['Last WO MAXIMO', e(official?.lastWO) || '—'], ['WO Engineering Judgement', unit ? e([official?.judgementWO, official?.judgementWOStatus].filter(Boolean).join(' · ')) || '—' : '—'],
    ['Tindak Lanjut sheet unit', list(unit?.points)],
  ];
  const newer = r => {
    if (!r.start || !judgement) return false;
    if (r.start.slice(0, 10) === judgement.slice(0, 10) && (!judgement.includes('T') || judgement.endsWith('T00:00:00'))) return false;
    return r.start > judgement;
  };
  const timeline = [
    ...fo.map(r => ({date:r.start, kind:'FO', desc:e(r.desc), detail:r.mwh == null ? '—' : n(r.mwh) + ' MWh', highlight:newer(r)})),
    ...sr.map(r => ({date:r.date, kind:'SR', desc:e([r.id,r.desc].filter(Boolean).join(' · ')), detail:e([r.status, r.wo ? 'WO ' + r.wo : '', r.woStatus].filter(Boolean).join(' · '))})),
  ];
  if (judgement) timeline.push({date:judgement, kind:'Engineering Judgement', desc:e(official.program) || '—', detail:e(official.judgementWO) || '—'});
  timeline.sort((a, b) => b.date.localeCompare(a.date));
  return panel(e(asset), `<dl class="details">${identity.map(([label, value]) => `<div><dt>${label}</dt><dd>${value}</dd></div>`).join('')}</dl>`,
    e(row.desc) || '—', '<a class="kks" href="#detail">Cari aset lain</a>')
    + panel('Kronologi Aset', table('timeline', ['Tanggal','Kejadian','Uraian','Rincian'], timeline.map(item => {
      const cells = [time(item.date), item.kind + (item.highlight ? '<br><span class="pill orange">FO setelah Judgement</span>' : ''), item.desc, item.detail];
      cells.highlight = item.highlight;
      return cells;
    }), {className:'timeline'}),
    'SR dan WO ditampilkan sebagai riwayat aset berdasarkan KKS. Hubungan dengan FO tertentu memerlukan bukti tanggal dan uraian.')
    + `<div class="grid">${panel('Riwayat FO', table('asset-fo', foHeaders, fo.map(foCells)))}${panel('Riwayat SR & WO', table('asset-sr', srHeaders, sr.map(srCells)), 'Diurutkan dari tanggal pelaporan terbaru.')}</div>`;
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
      'Grafik dan tabel mengikuti dua tanggal yang dipilih.', controls);
  if (!ordered) return header;
  return header + panel('Perpindahan Status · simulasi', horizontal(transitions),
      `${n(moved.length)} aset berubah · ${n(rows.length - moved.length)} aset tetap · ${n(rows.length)} aset dalam filter`)
    + panel('Daftar Aset yang Berubah Status', table('history-preview-changes',
      ['Nomor', 'KKS Number', 'Deskripsi Aset', `Wellness ${first.label}`, `Wellness ${last.label}`], changedRows, {copyable:true}),
      'Status pada snapshot berlabel Dummy merupakan simulasi.');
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
    '<a class="kks" href="#history/preview">Pratinjau perbandingan</a>') + selectedList;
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
    'Grafik dan tabel mengikuti dua tanggal yang dipilih.', controls)
    + selectedList
    + (ordered ? panel('Daftar Aset yang Berubah Status', table('history-diff', headers, rows, {copyable:true}),
      'KKS harus memiliki status valid pada kedua tanggal.') : '');
}

const renderers = {summary, priority, fo:foPage, sr:srPage, quality, detail:detailPage, history:historyPage};

function renderContent() {
  if (!data) return;
  actions = [];
  const invalidRange = (page === 'fo' || page === 'sr') && filters.from && filters.to && filters.from > filters.to;
  $('#content').innerHTML = `<p class="notice">${e(activeFilterText())}</p>` + (invalidRange
    ? empty('Tanggal awal harus lebih awal dari atau sama dengan tanggal akhir.')
    : renderers[page]());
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
  drill = {};
  pagesOfTables.clear();
  if (id === 'plant' || id === 'unit') renderFilters();
  if (page === 'detail' && asset && id === 'search') {
    location.hash = 'detail';
    return;
  }
  renderContent();
}

export function mountDashboard(result, {external = []} = {}) {
  externalPages = new Set(external);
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
    if (control.id === 'preview-from' || control.id === 'preview-to') {
    if (control.id === 'preview-from') previewFrom = control.value;
    else previewTo = control.value;
    showDrill({});
    document.getElementById(control.id)?.focus();
  }
  if (control.id === 'history-from') historyFrom = control.value;
    else historyTo = control.value;
    showDrill({});
  }
});
register(document, 'keydown', event => {
  if (event.target.id === 'search' && event.key === 'Enter' && page === 'detail') {
    const key = filters.search.replace(/\s/g, '').toUpperCase();
    if (maximo.has(key) || sheet.has(key) || foByKey.has(key) || srByKey.has(key)) location.hash = 'detail/' + encodeURIComponent(key);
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
  issues = qualityIssues();
  route();
  return () => controller.abort();
}
