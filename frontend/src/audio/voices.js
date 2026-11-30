export function findVoiceForLocale(voices, locale) {
  if (!Array.isArray(voices) || voices.length === 0 || !locale) return null;
  const normalizedLocale = locale.replace(/_/g, '-').toLowerCase();
  const baseLanguage = normalizedLocale.split('-')[0];
  const withNormalizedLang = voices.map((voice) => ({
    voice,
    lang: (voice?.lang || '').replace(/_/g, '-').toLowerCase(),
  }));

  return withNormalizedLang.find(({ lang }) => lang === normalizedLocale)?.voice
    || withNormalizedLang.find(({ lang }) => lang === baseLanguage || lang.startsWith(`${baseLanguage}-`))?.voice
    || null;
}

export function sanitizeTextForSpeech(text) {
  if (typeof text !== 'string') return '';
  return text
    .replace(/\r\n/g, '\n')
    .replace(/^#{1,6}\s+/gm, '')
    .replace(/\*\*(.*?)\*\*/g, '$1')
    .replace(/__(.*?)__/g, '$1')
    .replace(/`([^`]+)`/g, '$1')
    .replace(/^\s*[-*•]\s+/gm, '')
    .replace(/\|+/g, ' ')
    .replace(/[ \t]+/g, ' ')
    .replace(/\n{2,}/g, '\n')
    .trim();
}

export function splitSpeechChunks(text, maxLength = 180) {
  const cleaned = sanitizeTextForSpeech(text);
  if (!cleaned) return [];
  if (cleaned.length <= maxLength) return [cleaned];

  const segments = cleaned
    .split(/(?<=[.!?।॥\n])\s+|\n+/)
    .map((part) => part.trim())
    .filter(Boolean);

  const chunks = [];
  let current = '';

  const pushOversized = (segment) => {
    const words = segment.split(/\s+/);
    let piece = '';
    for (const word of words) {
      const candidate = piece ? `${piece} ${word}` : word;
      if (candidate.length <= maxLength) {
        piece = candidate;
      } else {
        if (piece) chunks.push(piece);
        piece = word;
      }
    }
    if (piece) chunks.push(piece);
  };

  for (const segment of segments) {
    if (segment.length > maxLength) {
      if (current) {
        chunks.push(current);
        current = '';
      }
      pushOversized(segment);
      continue;
    }
    const candidate = current ? `${current} ${segment}` : segment;
    if (candidate.length <= maxLength) {
      current = candidate;
    } else {
      if (current) chunks.push(current);
      current = segment;
    }
  }
  if (current) chunks.push(current);
  return chunks;
}

export function supportsAudioRecording(browserWindow) {
  return Boolean(browserWindow?.mediaDevices?.getUserMedia && browserWindow?.MediaRecorder);
}

export function getSpeechRecognitionConstructor(browserWindow) {
  return browserWindow?.SpeechRecognition || browserWindow?.webkitSpeechRecognition || null;
}

export function configureSpeechRecognition(recognition, locale) {
  recognition.lang = locale;
  recognition.continuous = false;
  recognition.interimResults = true;
  recognition.maxAlternatives = 1;
  return recognition;
}

export function getFinalRecognitionText(results) {
  let transcript = '';
  for (let index = 0; index < results.length; index += 1) {
    const result = results[index];
    if (result?.isFinal) transcript += result[0]?.transcript || '';
  }
  return transcript.trim();
}

export function speechRecognitionError(error, strings) {
  return ({
    'not-allowed': strings.permissionDenied,
    'service-not-allowed': strings.permissionDenied,
    'audio-capture': strings.microphoneMissing,
    'no-speech': strings.noSpeech,
    network: strings.network,
    'language-not-supported': strings.languageUnsupported,
    aborted: '',
  })[error] ?? strings.recordingFailed;
}
