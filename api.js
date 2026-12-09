const API_ROOT = '/api';

export async function api(path, options = {}) {
  const headers = new Headers(options.headers || {});
  let body = options.body;
  if (body !== undefined && !(body instanceof FormData) && typeof body !== 'string') {
    headers.set('Content-Type', 'application/json');
    body = JSON.stringify(body);
  }
  const response = await fetch(`${API_ROOT}${path}`, { ...options, headers, body });
  if (response.status === 204) return null;
  const contentType = response.headers.get('content-type') || '';
  const payload = contentType.includes('application/json') ? await response.json() : await response.text();
  if (!response.ok) {
    const message = typeof payload === 'object' && payload?.detail
      ? (Array.isArray(payload.detail) ? payload.detail.map(item => item.msg).join(', ') : payload.detail)
      : `Error ${response.status}`;
    throw new Error(message);
  }
  return payload;
}

export const getWorks = () => api('/works');
export const getSagas = () => api('/sagas');
export const getStats = () => api('/stats');
export const getRecommendations = () => api('/recommendations');
export const getSettings = () => api('/settings');
export const getWork = id => api(`/works/${id}`);
export const saveWork = (data, id = null) => api(id ? `/works/${id}` : '/works', { method: id ? 'PUT' : 'POST', body: data });
export const removeWork = id => api(`/works/${id}`, { method: 'DELETE' });
export const advanceWork = id => api(`/works/${id}/advance`, { method: 'POST' });
export const savePause = (id, pause_time) => api(`/works/${id}/pause`, { method: 'PUT', body: { pause_time } });
export const saveSaga = data => api('/sagas', { method: 'POST', body: data });
export const deleteSaga = id => api(`/sagas/${id}`, { method: 'DELETE' });
export const setSagaPosition = (id, absolute_unit) => api(`/sagas/${id}/absolute-position`, { method: 'PUT', body: { absolute_unit } });
export const advanceSaga = id => api(`/sagas/${id}/advance`, { method: 'POST' });
export const searchMetadata = (provider, q) => api(`/metadata/search?provider=${encodeURIComponent(provider)}&q=${encodeURIComponent(q)}`);
export const suggestSaga = title => api(`/metadata/suggest-saga?title=${encodeURIComponent(title)}`);
export const getRoulettePick = filters => {
  const params = new URLSearchParams(filters);
  return api(`/roulette?${params.toString()}`);
};
