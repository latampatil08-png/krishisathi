import { useCallback, useEffect, useRef, useState } from 'react';
import { findVoiceForLocale, splitSpeechChunks } from '../audio/voices.js';

function getMissingVoiceNotice(langInfo) {
  if (langInfo.code === 'kn') {
    return `${langInfo.nativeName} ಧ್ವನಿ ಈ ಸಾಧನದಲ್ಲಿ ಲಭ್ಯವಿಲ್ಲ. ನೀವು ಮೇಲಿನ ಉತ್ತರವನ್ನು ಓದಬಹುದು.`;
  }
  if (langInfo.code === 'hi') {
    return `${langInfo.nativeName} आवाज़ इस डिवाइस पर उपलब्ध नहीं है। आप ऊपर दिया गया उत्तर पढ़ सकते हैं।`;
  }
  return 'An English voice is not available on this device. You can still read the answer above.';
}

function getUnsupportedNotice(langInfo) {
  if (langInfo.code === 'kn') return 'ಈ ಬ್ರೌಸರ್‌ನಲ್ಲಿ ಧ್ವನಿ ಓದು ಲಭ್ಯವಿಲ್ಲ. ನೀವು ಮೇಲಿನ ಉತ್ತರವನ್ನು ಓದಬಹುದು.';
  if (langInfo.code === 'hi') return 'इस ब्राउज़र में आवाज़ पढ़ने की सुविधा उपलब्ध नहीं है। आप ऊपर दिया गया उत्तर पढ़ सकते हैं।';
  return 'Speech playback is unavailable in this browser. You can still read the answer above.';
}

function getPlaybackErrorNotice(langInfo) {
  if (langInfo.code === 'kn') return 'ಧ್ವನಿ ಓದಲು ಸಾಧ್ಯವಾಗಲಿಲ್ಲ. ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ ಅಥವಾ ಮೇಲಿನ ಉತ್ತರವನ್ನು ಓದಿ.';
  if (langInfo.code === 'hi') return 'आवाज़ नहीं पढ़ी जा सकी। फिर कोशिश करें या ऊपर दिया गया उत्तर पढ़ें।';
  return 'Speech playback failed. Please try again or read the answer above.';
}

export function useSpeechSynthesis(language) {
  const [speakingId, setSpeakingId] = useState(null);
  const [isPaused, setIsPaused] = useState(false);
  const [voices, setVoices] = useState([]);
  const [notice, setNotice] = useState('');
  const languageRef = useRef(language);
  const voicesRef = useRef([]);
  const speakingIdRef = useRef(null);
  const sessionRef = useRef(0);
  const utteranceRef = useRef(null);
  const startTimerRef = useRef(null);

  useEffect(() => { languageRef.current = language; }, [language]);

  const syncVoices = useCallback(() => {
    if (typeof window === 'undefined' || !('speechSynthesis' in window)) return [];
    const loaded = window.speechSynthesis.getVoices() || [];
    voicesRef.current = loaded;
    setVoices(loaded);
    return loaded;
  }, []);

  useEffect(() => {
    if (typeof window === 'undefined' || !('speechSynthesis' in window)) return undefined;
    const synth = window.speechSynthesis;
    syncVoices();
    if (typeof synth.addEventListener === 'function') {
      synth.addEventListener('voiceschanged', syncVoices);
      return () => synth.removeEventListener('voiceschanged', syncVoices);
    }
    synth.onvoiceschanged = syncVoices;
    return () => {
      if (synth.onvoiceschanged === syncVoices) synth.onvoiceschanged = null;
    };
  }, [syncVoices]);

  const clearPendingTimer = useCallback(() => {
    if (startTimerRef.current) {
      clearTimeout(startTimerRef.current);
      startTimerRef.current = null;
    }
  }, []);

  const stop = useCallback(() => {
    sessionRef.current += 1;
    clearPendingTimer();
    utteranceRef.current = null;
    speakingIdRef.current = null;
    if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
      window.speechSynthesis.cancel();
    }
    setSpeakingId(null);
    setIsPaused(false);
  }, [clearPendingTimer]);

  const pause = useCallback(() => {
    if (typeof window !== 'undefined' && 'speechSynthesis' in window && speakingIdRef.current) {
      window.speechSynthesis.pause();
      setIsPaused(true);
    }
  }, []);

  const resume = useCallback(() => {
    if (typeof window !== 'undefined' && 'speechSynthesis' in window && speakingIdRef.current) {
      window.speechSynthesis.resume();
      setIsPaused(false);
    }
  }, []);

  const waitForVoices = useCallback(() => {
    const immediate = syncVoices();
    if (immediate.length > 0 || typeof window === 'undefined' || !('speechSynthesis' in window)) {
      return Promise.resolve(immediate);
    }
    return new Promise((resolve) => {
      const synth = window.speechSynthesis;
      let done = false;
      const finish = () => {
        if (done) return;
        done = true;
        synth.removeEventListener?.('voiceschanged', finish);
        clearTimeout(timeoutId);
        resolve(syncVoices());
      };
      const timeoutId = setTimeout(finish, 350);
      synth.addEventListener?.('voiceschanged', finish);
    });
  }, [syncVoices]);

  const speak = useCallback(async (text, id, languageOverride = null) => {
    const targetLanguage = languageOverride || languageRef.current;
    setNotice('');

    if (typeof window === 'undefined' || !('speechSynthesis' in window) || typeof SpeechSynthesisUtterance === 'undefined') {
      setNotice(getUnsupportedNotice(targetLanguage));
      return;
    }

    const chunks = splitSpeechChunks(text);
    if (chunks.length === 0) return;

    const session = ++sessionRef.current;
    clearPendingTimer();

    const availableVoices = voicesRef.current.length > 0 ? voicesRef.current : await waitForVoices();
    if (session !== sessionRef.current) return;

    const voice = findVoiceForLocale(availableVoices, targetLanguage.locale);
    if (availableVoices.length > 0 && !voice) {
      window.speechSynthesis.cancel();
      utteranceRef.current = null;
      speakingIdRef.current = null;
      setSpeakingId(null);
      setIsPaused(false);
      setNotice(getMissingVoiceNotice(targetLanguage));
      return;
    }

    const synth = window.speechSynthesis;
    const wasActive = synth.speaking || synth.pending || synth.paused;
    synth.cancel();

    speakingIdRef.current = id;
    setSpeakingId(id);
    setIsPaused(false);

    const speakChunk = (index) => {
      if (session !== sessionRef.current) return;
      if (index >= chunks.length) {
        utteranceRef.current = null;
        speakingIdRef.current = null;
        setSpeakingId(null);
        setIsPaused(false);
        return;
      }

      const utterance = new SpeechSynthesisUtterance(chunks[index]);
      utteranceRef.current = utterance;
      if (voice) {
        utterance.voice = voice;
        utterance.lang = voice.lang || targetLanguage.locale;
      } else {
        utterance.lang = targetLanguage.locale;
      }

      utterance.onstart = () => {
        if (session !== sessionRef.current) return;
        speakingIdRef.current = id;
        setSpeakingId(id);
      };
      utterance.onpause = () => {
        if (session === sessionRef.current) setIsPaused(true);
      };
      utterance.onresume = () => {
        if (session === sessionRef.current) setIsPaused(false);
      };
      utterance.onend = () => {
        if (session !== sessionRef.current) return;
        speakChunk(index + 1);
      };
      utterance.onerror = (event) => {
        if (session !== sessionRef.current) return;
        const reason = event?.error;
        if (reason === 'canceled' || reason === 'interrupted') return;
        utteranceRef.current = null;
        speakingIdRef.current = null;
        setSpeakingId(null);
        setIsPaused(false);
        setNotice(
          reason === 'language-unavailable' || reason === 'voice-unavailable'
            ? getMissingVoiceNotice(targetLanguage)
            : getPlaybackErrorNotice(targetLanguage),
        );
      };

      synth.speak(utterance);
    };

    if (wasActive) {
      startTimerRef.current = setTimeout(() => {
        startTimerRef.current = null;
        speakChunk(0);
      }, 60);
    } else {
      speakChunk(0);
    }
  }, [clearPendingTimer, waitForVoices]);

  useEffect(() => () => {
    sessionRef.current += 1;
    clearPendingTimer();
    utteranceRef.current = null;
    if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
      window.speechSynthesis.cancel();
    }
  }, [clearPendingTimer]);

  return { speakingId, isPaused, voicesCount: voices.length, notice, speak, stop, pause, resume };
}
