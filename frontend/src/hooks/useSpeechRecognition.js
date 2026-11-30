import { useCallback, useEffect, useRef, useState } from 'react';
import { transcribeAudio, AssistantApiError } from '../api/assistant.js';
import { voiceCopy } from '../i18n.js';
import { configureSpeechRecognition, getFinalRecognitionText, getSpeechRecognitionConstructor, speechRecognitionError, supportsAudioRecording } from '../audio/voices.js';

function getRecorderOptions() {
  if (!window.MediaRecorder?.isTypeSupported) return {};
  const mimeType = ['audio/webm;codecs=opus', 'audio/ogg;codecs=opus', 'audio/mp4']
    .find((candidate) => window.MediaRecorder.isTypeSupported(candidate));
  return mimeType ? { mimeType } : {};
}

export function useSpeechRecognition(language, onTranscript) {
  const [isListening, setIsListening] = useState(false);
  const [isStarting, setIsStarting] = useState(false);
  const [isTranscribing, setIsTranscribing] = useState(false);
  const [error, setError] = useState('');
  const [mode, setMode] = useState(() => typeof window !== 'undefined' && getSpeechRecognitionConstructor(window) ? 'browser' : 'server');
  const recorderRef = useRef(null);
  const recognitionRef = useRef(null);
  const streamRef = useRef(null);
  const chunksRef = useRef([]);
  const abortRef = useRef(null);
  const timerRef = useRef(null);
  const sessionRef = useRef(0);
  const startingRef = useRef(false);
  const callbackRef = useRef(onTranscript);
  const languageRef = useRef(language);
  const finalTranscriptRef = useRef('');
  const recognitionErrorRef = useRef(false);
  const unsupportedLocaleRef = useRef(new Set());
  useEffect(() => { callbackRef.current = onTranscript; }, [onTranscript]);
  useEffect(() => { languageRef.current = language; }, [language]);

  const releaseStream = useCallback(() => {
    if (timerRef.current) clearTimeout(timerRef.current);
    timerRef.current = null;
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
  }, []);

  const startServerRecorder = useCallback(async (session) => {
    const strings = voiceCopy[languageRef.current.code];
    if (!supportsAudioRecording(window)) {
      setMode('unsupported');
      setError(strings.speechUnavailable);
      startingRef.current = false;
      setIsStarting(false);
      return;
    }
    setMode('server');
    let stream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (session !== sessionRef.current) { stream.getTracks().forEach((track) => track.stop()); startingRef.current = false; setIsStarting(false); return; }
      streamRef.current = stream;
      const recorder = new MediaRecorder(stream, getRecorderOptions());
      recorderRef.current = recorder;
      chunksRef.current = [];
      recorder.ondataavailable = (event) => { if (event.data?.size) chunksRef.current.push(event.data); };
      recorder.onerror = () => {
        startingRef.current = false; setIsStarting(false); releaseStream(); setIsListening(false); setError(strings.recordingFailed);
      };
      recorder.onstop = async () => {
        const mimeType = recorder.mimeType || chunksRef.current[0]?.type || 'audio/webm';
        const audio = new Blob(chunksRef.current, { type: mimeType });
        chunksRef.current = []; releaseStream(); startingRef.current = false; setIsStarting(false); setIsListening(false);
        if (session !== sessionRef.current) return;
        if (!audio.size) { setError(strings.emptyAudio); return; }
        setIsTranscribing(true);
        const controller = new AbortController(); abortRef.current = controller;
        try {
          const result = await transcribeAudio(audio, languageRef.current.code, controller.signal);
          if (session === sessionRef.current) {
            const text = result.text?.trim();
            if (text) callbackRef.current(text); else setError(strings.unclearSpeech);
          }
        } catch (failure) {
          if (session !== sessionRef.current || failure.code === 'cancelled') return;
          const code = failure instanceof AssistantApiError ? failure.code : 'transcription_failed';
          setError({ ai_not_configured: strings.transcriptionNotConfigured, transcription_timeout: strings.transcriptionTimeout,
            timeout: strings.transcriptionTimeout, transcription_unavailable: strings.transcriptionUnavailable,
            network_error: strings.transcriptionNetwork, unsupported_audio: strings.speechUnavailable,
            unclear_speech: strings.unclearSpeech, empty_audio: strings.emptyAudio }[code] || strings.transcriptionFailed);
        } finally { if (session === sessionRef.current) setIsTranscribing(false); abortRef.current = null; }
      };
      recorder.start(250); startingRef.current = false; setIsStarting(false); setIsListening(true);
      timerRef.current = setTimeout(() => { if (recorder.state === 'recording') recorder.stop(); }, 60000);
    } catch (failure) {
      startingRef.current = false; setIsStarting(false);
      stream?.getTracks().forEach((track) => track.stop()); streamRef.current = null;
      if (failure.name === 'NotAllowedError' || failure.name === 'SecurityError') setError(strings.permissionDenied);
      else if (failure.name === 'NotFoundError' || failure.name === 'DevicesNotFoundError') setError(strings.microphoneMissing);
      else if (failure.name === 'NotReadableError' || failure.name === 'TrackStartError') setError(strings.microphoneBusy);
      else setError(strings.recordingFailed);
      setIsListening(false);
    }
  }, [releaseStream]);

  const start = useCallback(async () => {
    if (startingRef.current || recognitionRef.current || recorderRef.current?.state === 'recording' || isListening || isTranscribing) return;
    startingRef.current = true;
    const session = ++sessionRef.current;
    const strings = voiceCopy[languageRef.current.code];
    setError(''); setIsTranscribing(false); setIsStarting(true); finalTranscriptRef.current = ''; recognitionErrorRef.current = false;
    if (typeof window !== 'undefined' && window.isSecureContext === false) {
      startingRef.current = false;
      setIsStarting(false);
      setError(strings.insecureContext);
      return;
    }
    const Recognition = getSpeechRecognitionConstructor(window);
    if (!Recognition || unsupportedLocaleRef.current.has(languageRef.current.locale)) { await startServerRecorder(session); return; }

    setMode('browser');
    try {
      const recognition = new Recognition();
      recognitionRef.current = recognition;
      configureSpeechRecognition(recognition, languageRef.current.locale);
      recognition.onstart = () => { if (session === sessionRef.current) { startingRef.current = false; setIsStarting(false); setIsListening(true); } };
      recognition.onresult = (event) => {
        if (session !== sessionRef.current) return;
        const finalText = getFinalRecognitionText(event.results);
        if (finalText && finalText !== finalTranscriptRef.current) {
          finalTranscriptRef.current = finalText;
          callbackRef.current(finalText);
        }
      };
      recognition.onerror = (event) => {
        if (session !== sessionRef.current) return;
        startingRef.current = false; setIsStarting(false);
        if (event.error === 'language-not-supported') unsupportedLocaleRef.current.add(languageRef.current.locale);
        recognitionErrorRef.current = true;
        const message = speechRecognitionError(event.error, strings);
        if (message) setError(message);
        setIsListening(false);
      };
      recognition.onend = () => {
        if (session !== sessionRef.current) return;
        startingRef.current = false; setIsStarting(false);
        setIsListening(false);
        recognitionRef.current = null;
        if (!recognitionErrorRef.current && !finalTranscriptRef.current) setError(strings.noSpeech);
      };
      recognition.start();
    } catch (failure) {
      startingRef.current = false; setIsStarting(false);
      recognitionRef.current = null; setIsListening(false);
      if (failure.name === 'NotAllowedError' || failure.name === 'SecurityError') setError(strings.permissionDenied);
      else setError(strings.recordingFailed);
    }
  }, [isListening, isTranscribing, startServerRecorder]);

  const stop = useCallback(() => {
    if (recognitionRef.current) { try { recognitionRef.current.stop(); } catch { /* already stopped */ } }
    else if (recorderRef.current?.state === 'recording') recorderRef.current.stop();
  }, []);

  const cancel = useCallback(() => {
    sessionRef.current += 1;
    startingRef.current = false;
    abortRef.current?.abort(); abortRef.current = null;
    const recognition = recognitionRef.current; recognitionRef.current = null;
    try { recognition?.abort(); } catch { /* already stopped */ }
    const recorder = recorderRef.current; recorderRef.current = null; chunksRef.current = [];
    releaseStream();
    if (recorder?.state === 'recording') recorder.stop();
    setIsListening(false); setIsStarting(false); setIsTranscribing(false);
  }, [releaseStream]);

  useEffect(() => () => {
    sessionRef.current += 1; abortRef.current?.abort();
    try { recognitionRef.current?.abort(); } catch { /* already stopped */ }
    if (recorderRef.current?.state === 'recording') recorderRef.current.stop();
    releaseStream();
  }, [releaseStream]);

  const browserSupported = typeof window !== 'undefined' && Boolean(getSpeechRecognitionConstructor(window));
  const fallbackSupported = typeof window !== 'undefined' && supportsAudioRecording(window);
  return { isListening, isStarting, isTranscribing, isLoading: isListening || isStarting || isTranscribing, error,
    mode, supported: browserSupported || fallbackSupported, start, stop, cancel };
}
