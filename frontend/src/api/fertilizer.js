const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000';

async function request(path, options = {}) {
  let response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...options,
      headers: { Accept: 'application/json', ...(options.body ? { 'Content-Type': 'application/json' } : {}) },
      signal: AbortSignal.timeout(12000),
    });
  } catch {
    throw new Error('Could not reach the backend. Check that the API is running.');
  }
  if (response.status === 204) return null;
  let result;
  try { result = await response.json(); } catch { throw new Error('The backend returned an invalid response.'); }
  if (!response.ok) {
    const detail = result.detail;
    const message = Array.isArray(detail)
      ? detail.map((item) => item?.msg).filter(Boolean).join('; ')
      : detail?.message;
    throw new Error(message || 'The request could not be completed.');
  }
  return result;
}

export const listFarmers = () => request('/farmers');
export const saveFarmer = (data, id) => request(id ? `/farmers/${encodeURIComponent(id)}` : '/farmers', { method: id ? 'PUT' : 'POST', body: JSON.stringify(data) });
export const deleteFarmer = (id) => request(`/farmers/${encodeURIComponent(id)}`, { method: 'DELETE' });
export function listRecords(filters = {}) {
  const query = new URLSearchParams(Object.entries(filters).filter(([, value]) => value));
  return request(`/fertilizer-records${query.size ? `?${query}` : ''}`);
}
export const saveRecord = (data, id) => request(id ? `/fertilizer-records/${encodeURIComponent(id)}` : '/fertilizer-records', { method: id ? 'PUT' : 'POST', body: JSON.stringify(data) });
export const deleteRecord = (id) => request(`/fertilizer-records/${encodeURIComponent(id)}`, { method: 'DELETE' });
export const getFertilizerReport = () => request('/reports/fertilizer');

export function listExpenses(filters = {}) {
  const query = new URLSearchParams(Object.entries(filters).filter(([, value]) => value));
  return request(`/expenses${query.size ? `?${query}` : ''}`);
}
export const saveExpense = (data, id) => request(id ? `/expenses/${encodeURIComponent(id)}` : '/expenses', { method: id ? 'PUT' : 'POST', body: JSON.stringify(data) });
export const deleteExpense = (id) => request(`/expenses/${encodeURIComponent(id)}`, { method: 'DELETE' });

export function listActivities(filters = {}) {
  const query = new URLSearchParams(Object.entries(filters).filter(([, value]) => value));
  return request(`/activities${query.size ? `?${query}` : ''}`);
}
export const saveActivity = (data, id) => request(id ? `/activities/${encodeURIComponent(id)}` : '/activities', { method: id ? 'PUT' : 'POST', body: JSON.stringify(data) });
export const deleteActivity = (id) => request(`/activities/${encodeURIComponent(id)}`, { method: 'DELETE' });

export const saveRecordsBatch = (data) => request('/records/batch', { method: 'POST', body: JSON.stringify(data) });
export const getFarmingReport = () => request('/reports/farming');
