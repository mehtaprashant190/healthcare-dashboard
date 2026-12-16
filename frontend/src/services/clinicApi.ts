const API_BASE = (import.meta as any).env?.VITE_API_URL || '';

export function formatErrorDetail(detail: unknown): string {
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) {
    return detail
      .map(item => {
        if (typeof item === 'string') return item;
        if (item && typeof item === 'object') {
          const loc = Array.isArray((item as any).loc)
            ? (item as any).loc.filter((s: any) => s !== 'body').join(' -> ')
            : '';
          const msg = (item as any).msg || JSON.stringify(item);
          return loc ? `${loc}: ${msg}` : msg;
        }
        return String(item);
      })
      .join('; ');
  }
  if (detail && typeof detail === 'object') {
    return (detail as any).message || (detail as any).msg || JSON.stringify(detail);
  }
  return 'Request failed';
}

export async function apiRequest<T = any>(path: string, method = 'GET', body?: unknown): Promise<T> {
  const headers: Record<string, string> = {};
  const hospitalId = localStorage.getItem('clinic_hospital_id');
  if (hospitalId) headers['X-Hospital-ID'] = hospitalId;
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  const response = await fetch(`${API_BASE}${path}`, {
    method,
    credentials: 'include',
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const errorMsg = data.detail ? formatErrorDetail(data.detail) : `Request failed (${response.status})`;
    throw new Error(errorMsg);
  }
  return data as T;
}

export async function apiDownload(path: string): Promise<Blob> {
  const headers: Record<string, string> = {};
  const hospitalId = localStorage.getItem('clinic_hospital_id');
  if (hospitalId) headers['X-Hospital-ID'] = hospitalId;
  const response = await fetch(`${API_BASE}${path}`, {
    credentials: 'include',
    headers,
  });
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    const errorMsg = data.detail ? formatErrorDetail(data.detail) : `Request failed (${response.status})`;
    throw new Error(errorMsg);
  }
  return response.blob();
}
