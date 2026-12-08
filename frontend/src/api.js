const API_BASE = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000/api/v1').replace(/\/$/, '');

export const DEMO_USER_ID =
  import.meta.env.VITE_DEMO_USER_ID || '00000000-0000-4000-8000-000000000001';

export async function api(path, options = {}) {
  const response = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      ...options.headers,
    },
  });

  const body = response.status === 204 ? null : await response.json().catch(() => null);
  if (!response.ok) {
    throw new Error(body?.detail || `Error HTTP ${response.status}`);
  }
  return body;
}

export const apiGet = (path) => api(path);
export const apiPost = (path, body) =>
  api(path, { method: 'POST', body: JSON.stringify(body) });
export const apiPatch = (path, body) =>
  api(path, { method: 'PATCH', body: JSON.stringify(body) });
export const apiDelete = (path) => api(path, { method: 'DELETE' });
