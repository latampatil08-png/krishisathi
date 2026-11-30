import test from 'node:test';
import assert from 'node:assert/strict';
import { configureSpeechRecognition, findVoiceForLocale, getFinalRecognitionText, getSpeechRecognitionConstructor, sanitizeTextForSpeech, speechRecognitionError, splitSpeechChunks, supportsAudioRecording } from '../src/audio/voices.js';
import { LANGUAGES, copy } from '../src/i18n.js';

test('the supported language picker has Kannada, Hindi, and English Indian locales', () => {
  assert.deepEqual(LANGUAGES.map(({ code }) => code), ['kn', 'hi', 'en']);
  for (const language of LANGUAGES) {
    assert.match(language.locale, /-IN$/);
    assert.ok(copy[language.code].welcome);
    assert.ok(copy[language.code].placeholder);
  }
});

test('speech playback chooses an exact locale voice and then a same-language fallback', () => {
  const voices = [
    { name: 'Hindi voice', lang: 'hi-IN' },
    { name: 'US English voice', lang: 'en-US' },
    { name: 'Bare Kannada voice', lang: 'kn' },
  ];
  assert.equal(findVoiceForLocale(voices, 'hi-IN'), voices[0]);
  assert.equal(findVoiceForLocale(voices, 'en-IN'), voices[1]);
  assert.equal(findVoiceForLocale(voices, 'kn-IN'), voices[2]);
  assert.equal(findVoiceForLocale([{ name: 'Underscore Kannada', lang: 'kn_IN' }], 'kn-IN')?.name, 'Underscore Kannada');
  assert.equal(findVoiceForLocale(voices.slice(0, 2), 'kn-IN'), null);
});

test('speech text sanitization and chunking prepare clean spoken segments', () => {
  assert.equal(sanitizeTextForSpeech('**Crop rotation** helps.\n- Good soil\n- Fewer pests'), 'Crop rotation helps.\nGood soil\nFewer pests');
  const chunks = splitSpeechChunks('First sentence about paddy crops. Second sentence about water timing. Third sentence about soil health.', 60);
  assert.equal(chunks.length, 3);
  assert.ok(chunks.every((chunk) => chunk.length <= 60));
});

test('audio recording support detection handles supported and unsupported browsers', () => {
  assert.equal(supportsAudioRecording({ mediaDevices: { getUserMedia() {} }, MediaRecorder: class {} }), true);
  assert.equal(supportsAudioRecording({ mediaDevices: { getUserMedia() {} } }), false);
  assert.equal(supportsAudioRecording({ MediaRecorder: class {} }), false);
  assert.equal(supportsAudioRecording(undefined), false);
});

test('browser recognition uses the selected Indian locale and conservative one-shot settings', () => {
  for (const locale of ['kn-IN', 'hi-IN', 'en-IN']) {
    const instance = configureSpeechRecognition({}, locale);
    assert.equal(instance.lang, locale);
    assert.equal(instance.continuous, false);
    assert.equal(instance.interimResults, true);
    assert.equal(instance.maxAlternatives, 1);
  }
});

test('recognition constructor and errors provide safe browser fallbacks', () => {
  const implementation = class {};
  assert.equal(getSpeechRecognitionConstructor({ SpeechRecognition: implementation }), implementation);
  assert.equal(getSpeechRecognitionConstructor({ webkitSpeechRecognition: implementation }), implementation);
  assert.equal(getSpeechRecognitionConstructor({}), null);
  const strings = { permissionDenied:'permission', microphoneMissing:'microphone', noSpeech:'empty', network:'network', languageUnsupported:'unsupported', recordingFailed:'failed' };
  assert.equal(speechRecognitionError('not-allowed', strings), 'permission');
  assert.equal(speechRecognitionError('audio-capture', strings), 'microphone');
  assert.equal(speechRecognitionError('no-speech', strings), 'empty');
  assert.equal(speechRecognitionError('language-not-supported', strings), 'unsupported');
  assert.equal(speechRecognitionError('network', strings), 'network');
  assert.equal(speechRecognitionError('service-not-allowed', strings), 'permission');
  assert.equal(speechRecognitionError('unknown', strings), 'failed');
});

test('only final recognized speech is copied into the editable question field', () => {
  const results = [
    { isFinal:false, 0:{ transcript:'incomplete words' } },
    { isFinal:true, 0:{ transcript:' My crop leaves are yellow. ' } },
  ];
  assert.equal(getFinalRecognitionText(results), 'My crop leaves are yellow.');
  assert.equal(getFinalRecognitionText([{ isFinal:false, 0:{ transcript:'uncertain words' } }]), '');
});
