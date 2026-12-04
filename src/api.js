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
  return new ApiError(detail || `Permintaan gagal (${response.status}).`, response.status);
}

export async function request(path, {method = 'GET', body, form} = {}) {
  const response = await fetch(path, {
    method,
    cache: 'no-store',
    headers: body ? {'Content-Type': 'application/json'} : undefined,
    body: form || (body ? JSON.stringify(body) : undefined),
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
