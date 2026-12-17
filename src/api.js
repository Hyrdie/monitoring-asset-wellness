export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

async function failure(response) {
  let detail = '';
  try {
    const body = await response.json();
    detail = Array.isArray(body.detail) ? body.detail.map(item => item.msg).join(' ') : body.detail;
  } catch { /* non-JSON error body */ }
  const fallback = response.status === 413 ? 'Ukuran file terlalu besar.' : `Permintaan gagal (${response.status}).`;
  return new ApiError(detail || fallback, response.status);
}

export async function request(path, {method = 'GET', body} = {}) {
  const response = await fetch(path, {
    method,
    cache: 'no-store',
    headers: body ? {'Content-Type': 'application/json'} : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!response.ok) throw await failure(response);
  return response.status === 204 ? null : response.json();
}

export async function download(path, {method = 'GET', body} = {}) {
  const response = await fetch(path, {
    method, cache: 'no-store',
    headers: body ? {'Content-Type': 'application/json'} : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!response.ok) throw await failure(response);
  const name = decodeURIComponent(/filename\*=UTF-8''([^;]+)/.exec(response.headers.get('Content-Disposition') || '')?.[1] || 'export');
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement('a');
  link.href = url;
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

// PUT a file to a (possibly signed, cross-origin) URL, reporting progress from 0 to 1.
export function sendFile(url, file, onProgress) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open('PUT', url);
    xhr.setRequestHeader('Content-Type', file.type || 'application/octet-stream');
    xhr.upload.onprogress = event => event.lengthComputable && onProgress?.(event.loaded / event.total);
    xhr.onload = () => xhr.status < 300 ? resolve()
      : reject(new ApiError(`Pengiriman file gagal (${xhr.status}). ${xhr.responseText.slice(0, 200)}`.trim(), xhr.status));
    xhr.onerror = () => reject(new ApiError('Pengiriman file gagal. Periksa koneksi lalu coba lagi.', 0));
    xhr.send(file);
  });
}
