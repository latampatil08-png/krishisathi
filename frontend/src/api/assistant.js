const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000';

export class AssistantApiError extends Error {
  constructor(message, { code = 'request_failed', status = 0 } = {}) {
    super(message);
    this.name = 'AssistantApiError';
    this.code = code;
    this.status = status;
  }
}

async function request(path, options) {
  let response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...options,
      headers: { Accept: 'application/json', ...(options?.body ? { 'Content-Type': 'application/json' } : {}), ...options?.headers },
      signal: AbortSignal.timeout(35000),
    });
  } catch (error) {
    const timeout = error.name === 'TimeoutError';
    throw new AssistantApiError(timeout ? 'request_timeout' : 'network_error', { code: timeout ? 'timeout' : 'network_error' });
  }

  let payload;
  try { payload = await response.json(); } catch { throw new AssistantApiError('invalid_response', { status: response.status, code: 'invalid_response' }); }
  if (!response.ok) {
    const detail = payload.detail;
    throw new AssistantApiError(detail?.message || 'request_failed', {
      status: response.status,
      code: detail?.code || 'request_failed',
    });
  }
  return payload;
}

export function askQuestion({ question, language, conversationId }) {
  return request('/ask', {
    method: 'POST',
    body: JSON.stringify({ question, language, ...(conversationId ? { conversation_id: conversationId } : {}) }),
  });
}

export function sendAssistantCommand({ text, language, conversationId, localDate }) {
  return request('/assistant/command', {
    method: 'POST',
    body: JSON.stringify({
      text,
      language,
      ...(conversationId ? { conversation_id: conversationId } : {}),
      ...(localDate ? { local_date: localDate } : {}),
    }),
  });
}

export async function getConversations() {
  const result = await request('/conversations', { method: 'GET' });
  return result.conversations;
}

export function getConversation(conversationId) {
  return request(`/conversations/${encodeURIComponent(conversationId)}`, { method: 'GET' });
}

export async function transcribeAudio(audioBlob, language, signal) {
  const form = new FormData();
  const extension = audioBlob.type.includes('ogg') ? 'ogg' : audioBlob.type.includes('mp4') ? 'mp4' : 'webm';
  form.append('audio', audioBlob, `farmer-question.${extension}`);
  form.append('language', language);
  let response;
  try {
    const timeoutSignal = AbortSignal.timeout(35000);
    const requestSignal = signal ? AbortSignal.any([signal, timeoutSignal]) : timeoutSignal;
    response = await fetch(`${API_BASE_URL}/transcribe`, {
      method: 'POST',
      body: form,
      signal: requestSignal,
      headers: { Accept: 'application/json' },
    });
  } catch (error) {
    throw new AssistantApiError(error.name === 'AbortError' ? 'request_cancelled' : error.name === 'TimeoutError' ? 'request_timeout' : 'network_error', {
      code: error.name === 'AbortError' ? 'cancelled' : error.name === 'TimeoutError' ? 'timeout' : 'network_error',
    });
  }
  let payload;
  try { payload = await response.json(); }
  catch { throw new AssistantApiError('invalid_response', { status: response.status, code: 'invalid_response' }); }
  if (!response.ok) {
    throw new AssistantApiError(payload.detail?.message || 'transcription_failed', {
      status: response.status,
      code: payload.detail?.code || 'transcription_failed',
    });
  }
  return payload;
}
