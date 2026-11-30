import { copy, LANGUAGES } from '../i18n.js';

export default function Conversation({ messages, language, emptyTitle, emptyText, speech, thinking = false, thinkingLabel = '', correctLabel = 'Correct details', onEditSaved = null }) {
  const t = copy[language];
  const you = language === 'en' ? 'You' : language === 'hi' ? 'आप' : 'ನೀವು';
  const assistantName = language === 'en' ? 'KrishiSathi' : language === 'hi' ? 'कृषिसाथी' : 'ಕೃಷಿಸಾಥಿ';
  const replayLabel = language === 'kn' ? 'ಮತ್ತೆ ಕೇಳಿ' : language === 'hi' ? 'फिर सुनें' : 'Replay';
  const pauseLabel = language === 'kn' ? 'ವಿರಾಮ' : language === 'hi' ? 'रोकें' : 'Pause';
  const resumeLabel = language === 'kn' ? 'ಮುಂದುವರಿಸಿ' : language === 'hi' ? 'जारी रखें' : 'Resume';
  const stopLabel = language === 'kn' ? 'ನಿಲ್ಲಿಸಿ' : language === 'hi' ? 'बंद करें' : 'Stop';

  return (
    <div className="conversation-list" aria-live="polite" aria-relevant="additions text">
      {messages.length === 0 && !thinking ? (
        <div className="empty-state"><div className="empty-state__icon" aria-hidden="true"><SproutIcon /></div><h3>{emptyTitle}</h3><p>{emptyText}</p></div>
      ) : messages.map((message) => {
        const messageLangInfo = LANGUAGES.find((item) => item.code === (message.language || language));
        const isCurrent = speech.speakingId === message.id;
        return (
          <article className={`message-row message-row--${message.role}`} key={message.id}>
            <span className="message-avatar" aria-hidden="true">{message.role === 'assistant' ? 'K' : you}</span>
            <div className="message-content">
              <span className="message-label">{message.role === 'assistant' ? assistantName : t.queuedPrefix}</span>
              <p>{message.text}</p>
              {message.role === 'assistant' && (
                <div className="playback-controls">
                  <button
                    type="button"
                    className="playback-button"
                    onClick={() => speech.speak(message.text, message.id, messageLangInfo)}
                  >
                    {replayLabel}
                  </button>
                  {isCurrent && (
                    <>
                      <button
                        type="button"
                        className="playback-button"
                        onClick={speech.isPaused ? speech.resume : speech.pause}
                      >
                        {speech.isPaused ? resumeLabel : pauseLabel}
                      </button>
                      <button type="button" className="playback-button" onClick={speech.stop}>
                        {stopLabel}
                      </button>
                    </>
                  )}
                  {message.savedRecords && onEditSaved && (
                    <button
                      type="button"
                      className="playback-button"
                      onClick={() => onEditSaved(message)}
                    >
                      {correctLabel}
                    </button>
                  )}
                </div>
              )}
            </div>
          </article>
        );
      })}
      {thinking && <article className="message-row message-row--assistant" aria-live="polite"><span className="message-avatar" aria-hidden="true">K</span><div className="message-content"><span className="message-label">{assistantName}</span><p className="thinking-text">{thinkingLabel}</p></div></article>}
      {speech.notice && <p className="speech-notice" role="status">{speech.notice}</p>}
    </div>
  );
}

function SproutIcon() {
  return <svg viewBox="0 0 48 48" fill="none" aria-hidden="true"><path d="M24 39V21" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round"/><path d="M24 27c-9 0-14-5-14-13 8 0 14 4 14 13Z" stroke="currentColor" strokeWidth="2.5" strokeLinejoin="round"/><path d="M24 21c0-8 5-13 14-13 0 8-5 13-14 13Z" stroke="currentColor" strokeWidth="2.5" strokeLinejoin="round"/><path d="M15 39h18" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round"/></svg>;
}
