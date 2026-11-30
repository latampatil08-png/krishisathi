import { useState } from 'react';

export default function MessageComposer({ t, draft, setDraft, onSubmit, recognition, voiceNotice, clearVoiceNotice, isLoading = false }) {
  const [showReview, setShowReview] = useState(false);
  const startRecording = () => { if (isLoading || recognition.isLoading) return; setDraft(''); setShowReview(true); clearVoiceNotice(); recognition.start(); };
  const changeDraft = (event) => { setDraft(event.target.value); if (!recognition.isListening && event.target.value) setShowReview(false); };
  const handleKeyDown = (event) => {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault();
      if (event.nativeEvent?.isComposing || event.keyCode === 229) return;
      if (draft.trim() && !recognition.isLoading && !isLoading) {
        event.currentTarget.form?.requestSubmit();
      }
    }
  };

  return (
    <form className="composer" onSubmit={onSubmit}>
      {showReview && <p className="review-hint">{t.review}</p>}
      <label className="visually-hidden" htmlFor="question-input">{t.placeholder}</label>
      <textarea id="question-input" className="question-input" rows="2" value={draft} onChange={changeDraft} onKeyDown={handleKeyDown} placeholder={t.placeholder} maxLength={2000} disabled={recognition.isLoading || isLoading} />
      <div className="composer-actions">
        <div className="composer-left">
          <button className={`mic-button${recognition.isListening ? ' mic-button--active' : ''}`} type="button" onClick={recognition.isStarting ? recognition.cancel : recognition.isListening ? recognition.stop : startRecording} aria-pressed={recognition.isListening || recognition.isStarting} disabled={isLoading || recognition.isTranscribing}><MicIcon />{recognition.isListening || recognition.isStarting ? t.stopRecording : t.microphone}</button>
          <span className={`recording-label${recognition.isLoading ? ' recording-label--active' : ''}`} aria-live="polite"><span className="recording-label__dot" />{recognition.isTranscribing ? t.transcribing : recognition.isStarting ? t.requestingMic : recognition.isListening ? t.recording : ''}</span>
        </div>
        <button className="send-button" type="submit" disabled={!draft.trim() || recognition.isLoading || isLoading}><span>{isLoading ? t.thinking : t.send}</span>{!isLoading && <SendIcon />}</button>
      </div>
      {showReview && draft && <div className="review-actions"><button type="button" className="text-button" onClick={startRecording}>{t.recordAgain}</button><button type="button" className="text-button" onClick={() => { setDraft(''); setShowReview(false); clearVoiceNotice(); }}>{t.clear}</button></div>}
      <p className="voice-privacy">{recognition.mode === 'browser' ? t.browserPrivacy : t.audioPrivacy}</p>
      {voiceNotice && <p className="voice-notice" role="status">{voiceNotice}</p>}
    </form>
  );
}

function MicIcon() { return <svg viewBox="0 0 20 20" fill="none" aria-hidden="true"><rect x="7" y="2.5" width="6" height="10" rx="3" stroke="currentColor" strokeWidth="1.7"/><path d="M4.5 9.5a5.5 5.5 0 0 0 11 0M10 15v3M7.5 18h5" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round"/></svg>; }
function SendIcon() { return <svg viewBox="0 0 20 20" fill="none" aria-hidden="true"><path d="m3 9 13-6-4.5 14-2.2-5.3L3 9Z" stroke="currentColor" strokeWidth="1.6" strokeLinejoin="round"/><path d="m9.3 11.7 3.3-3.3" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round"/></svg>; }
