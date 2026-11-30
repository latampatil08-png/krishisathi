const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000';

export async function getHealth() {
  let response;
  try {
    response = await fetch(`${API_BASE_URL}/health`, {
      headers: { Accept: 'application/json' },
      signal: AbortSignal.timeout(5000),
    });
  } catch (error) {
    if (error.name === 'TimeoutError') throw new Error('The backend took too long to respond.');
    throw new Error('Could not reach the backend. Check that the API is running.');
  }

  if (!response.ok) throw new Error(`Backend returned HTTP ${response.status}.`);
  try {
    return await response.json();
  } catch {
    throw new Error('The backend returned an invalid health response.');
  }
}
