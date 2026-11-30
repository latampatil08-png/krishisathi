import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import BackendStatus from './components/BackendStatus.jsx';
import Conversation from './components/Conversation.jsx';
import LanguagePicker from './components/LanguagePicker.jsx';
import MessageComposer from './components/MessageComposer.jsx';
import FertilizerTracker from './components/FertilizerTracker.jsx';
import MyRecords from './components/MyRecords.jsx';
import ReportsDashboard from './components/ReportsDashboard.jsx';
import RecordConfirmDialog from './components/RecordConfirmDialog.jsx';
import { useSpeechRecognition } from './hooks/useSpeechRecognition.js';
import { useSpeechSynthesis } from './hooks/useSpeechSynthesis.js';
import { getHealth } from './api/health.js';
import { AssistantApiError, getConversation, getConversations, sendAssistantCommand } from './api/assistant.js';
import { saveActivity, saveExpense, saveRecordsBatch } from './api/fertilizer.js';
import { copy, LANGUAGES, voiceCopy } from './i18n.js';
import { fertilizerCopy } from './fertilizerI18n.js';

export default function App() {
  const [language, setLanguage] = useState('kn');
  const [draft, setDraft] = useState('');
  const [messages, setMessages] = useState([]);
  const [conversationId, setConversationId] = useState(null);
  const [conversations, setConversations] = useState([]);
  const [historyOpen, setHistoryOpen] = useState(false);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [historyError, setHistoryError] = useState(false);
  const [chatLoading, setChatLoading] = useState(false);
  const [chatError, setChatError] = useState('');
  const [health, setHealth] = useState({ state: 'checking', error: '' });
  const [healthCheck, setHealthCheck] = useState(0);
  const [voiceNotice, setVoiceNotice] = useState('');
  const [page, setPage] = useState('assistant');
  const [dataVersion, setDataVersion] = useState(0);
  const [recordDraft, setRecordDraft] = useState(null);
  const submitLockRef = useRef(false);
  const t = { ...copy[language], ...voiceCopy[language], ...fertilizerCopy[language] };
  const languageInfo = useMemo(() => LANGUAGES.find((item) => item.code === language), [language]);
  const handleTranscript = useCallback((text) => { setDraft(text); setVoiceNotice(''); }, []);
  const recognition = useSpeechRecognition(languageInfo, handleTranscript);
  const speech = useSpeechSynthesis(languageInfo);

  useEffect(() => {
    let active = true;
    getHealth()
      .then((result) => active && setHealth({ state: result.status === 'ok' ? 'connected' : 'error', error: '' }))
      .catch((error) => active && setHealth({ state: 'error', error: error.message }));
    return () => { active = false; };
  }, [healthCheck]);

  useEffect(() => { if (recognition.error) setVoiceNotice(recognition.error); }, [recognition.error]);
  useEffect(() => { document.documentElement.lang = languageInfo.locale; }, [languageInfo.locale]);

  const refreshHistory = useCallback(async () => {
    setHistoryLoading(true);
    try { setConversations(await getConversations()); setHistoryError(false); }
    catch { setConversations([]); setHistoryError(true); }
    finally { setHistoryLoading(false); }
  }, []);
  useEffect(() => { refreshHistory(); }, [refreshHistory]);

  const submitQuestion = async (event) => {
    event.preventDefault();
    const question = draft.trim();
    if (!question || submitLockRef.current) return;
    submitLockRef.current = true;
    setChatError('');
    setChatLoading(true);
    try {
      const localDate = new Date().toISOString().slice(0, 10);
      const exchange = await sendAssistantCommand({ text: question, language, conversationId, localDate });
      const answerLanguage = LANGUAGES.find((item) => item.code === exchange.language) || languageInfo;
      setConversationId(exchange.conversation_id);
      setMessages((current) => [
        ...current,
        { id: exchange.question_message_id, role: 'user', text: exchange.question, language: exchange.language },
        { id: exchange.message_id, role: 'assistant', text: exchange.answer, language: exchange.language },
      ]);
      setDraft('');
      setHistoryOpen(false);
      if (exchange.intent === 'record' && (exchange.draft_expenses?.length || exchange.draft_activities?.length)) {
        setRecordDraft({
          mode: 'create',
          language: exchange.language,
          expenses: exchange.draft_expenses || [],
          activities: exchange.draft_activities || [],
        });
      }
      speech.speak(exchange.answer, exchange.message_id, answerLanguage);
      refreshHistory();
    } catch (error) {
      const errorCode = error instanceof AssistantApiError ? error.code : 'request_failed';
      if (errorCode === 'conversation_not_found') {
        setConversationId(null);
      }
      const mappedError = {
        ai_not_configured: t.notConfigured,
        ai_auth_failed: t.aiAuthFailed,
        ai_rate_limited: t.aiRateLimited,
        conversation_not_found: t.conversationNotFound,
        ai_timeout: t.requestTimeout,
        ai_unavailable: t.aiUnavailable,
        timeout: t.requestTimeout,
        network_error: t.networkError,
        invalid_response: t.aiUnavailable,
      }[errorCode];
      setChatError(
        mappedError ||
        (error instanceof AssistantApiError && error.message && !['request_failed', 'invalid_response'].includes(error.message)
          ? error.message
          : t.aiUnavailable),
      );
    } finally {
      submitLockRef.current = false;
      setChatLoading(false);
    }
  };

  const openConversation = async (id) => {
    setHistoryLoading(true);
    setChatError('');
    speech.stop();
    try {
      const saved = await getConversation(id);
      setConversationId(saved.id);
      setLanguage(saved.language);
      setMessages(saved.messages.map((message) => ({
        id: message.id,
        role: message.role,
        text: message.content,
        language: message.language,
      })));
      setDraft('');
      setHistoryOpen(false);
    } catch {
      setChatError(t.historyLoadError);
    } finally { setHistoryLoading(false); }
  };

  const startNewConversation = () => {
    speech.stop();
    setConversationId(null);
    setMessages([]);
    setDraft('');
    setChatError('');
    setHistoryOpen(false);
  };

  const selectLanguage = (code) => {
    recognition.cancel();
    speech.stop();
    setVoiceNotice('');
    setLanguage(code);
  };

  const confirmAndSaveRecord = async ({ mode, expenses, activities }) => {
    const targetLangCode = recordDraft?.language || language;
    const targetLangInfo = LANGUAGES.find((item) => item.code === targetLangCode) || languageInfo;
    if (mode === 'edit') {
      const updatedExpenses = await Promise.all(
        expenses.map(({ id, ...payload }) => saveExpense(payload, id).then((res) => res.expense)),
      );
      const updatedActivities = await Promise.all(
        activities.map(({ id, ...payload }) => saveActivity(payload, id).then((res) => res.activity)),
      );
      const total = updatedExpenses.reduce((s, e) => s + Number(e.total_cost || 0), 0)
        + updatedActivities.reduce((s, a) => s + Number(a.cost || 0), 0);
      const confirmText = targetLangCode === 'kn'
        ? `ದಾಖಲೆಯನ್ನು ನವೀಕರಿಸಲಾಗಿದೆ. ಒಟ್ಟು ಮೊತ್ತ ₹${total.toFixed(2)}.`
        : targetLangCode === 'hi'
          ? `रिकॉर्ड अपडेट किया गया। कुल राशि ₹${total.toFixed(2)}।`
          : `Updated saved record(s). Total amount ₹${total.toFixed(2)}.`;
      const msgId = `saved-${Date.now()}`;
      setMessages((current) => [
        ...current.map((m) => (m.id === recordDraft?.messageId ? { ...m, savedRecords: { expenses: updatedExpenses, activities: updatedActivities } } : m)),
        { id: msgId, role: 'assistant', text: confirmText, language: targetLangCode, savedRecords: { expenses: updatedExpenses, activities: updatedActivities } },
      ]);
      setRecordDraft(null);
      setDataVersion((v) => v + 1);
      speech.speak(confirmText, msgId, targetLangInfo);
      return;
    }

    const saved = await saveRecordsBatch({ language: targetLangCode, expenses, activities });
    const msgId = `saved-${Date.now()}`;
    setMessages((current) => [
      ...current,
      {
        id: msgId,
        role: 'assistant',
        text: saved.confirmation_text,
        language: targetLangCode,
        savedRecords: { expenses: saved.expenses, activities: saved.activities },
      },
    ]);
    setRecordDraft(null);
    setDataVersion((v) => v + 1);
    speech.speak(saved.confirmation_text, msgId, targetLangInfo);
  };

  const openCorrectionDialog = (message) => {
    if (!message?.savedRecords) return;
    setRecordDraft({
      mode: 'edit',
      messageId: message.id,
      language: message.language || language,
      expenses: message.savedRecords.expenses || [],
      activities: message.savedRecords.activities || [],
    });
  };

  return (
    <div className="app-shell">
      <header className="topbar">
        <a className="brand" href="#home" aria-label="KrishiSathi home">
          <span className="brand__mark" aria-hidden="true"><LeafIcon /></span>
          <span className="brand__name">Krishi<span>Sathi</span></span>
        </a>
        <BackendStatus health={health} onRetry={() => setHealthCheck((value) => value + 1)} label={t.backend} retryLabel={t.retry} language={language} />
      </header>
      <main id="home" className="dashboard">
        <section className="welcome-panel" aria-labelledby="welcome-heading">
          <div className="welcome-copy"><p className="eyebrow">{t.eyebrow}</p><h1 id="welcome-heading">{t.welcome}</h1><p className="welcome-subtitle">{t.subtitle}</p></div>
          <div className="language-control"><label htmlFor="language-select">{t.languageLabel}</label><LanguagePicker value={language} onChange={selectLanguage} /></div>
          <div className="field-art" aria-hidden="true"><span /><span /><span /><span /><span /></div>
        </section>
        <nav className="module-nav" aria-label="KrishiSathi modules">{[['assistant',t.navAssistant],['tracker',t.navTracker],['records',t.navRecords],['dashboard',t.navDashboard]].map(([id,label])=><button key={id} type="button" className={page===id?'module-nav__active':''} aria-current={page===id?'page':undefined} onClick={()=>setPage(id)}>{label}</button>)}</nav>
        {page==='assistant' && <section className="conversation-card" aria-labelledby="conversation-heading">
          <div className="conversation-heading"><div><p className="eyebrow">{t.workspace}</p><h2 id="conversation-heading">{t.conversation}</h2></div><div className="heading-actions"><button className="history-toggle" type="button" onClick={() => setHistoryOpen((open) => !open)} aria-expanded={historyOpen}>{t.history} <span aria-hidden="true">▾</span></button><div className="language-chip"><span className="language-chip__dot" />{languageInfo.nativeName}</div></div></div>
          {historyOpen && <section className="history-panel" aria-label={t.history}><div className="history-panel__heading"><strong>{t.history}</strong><button className="new-chat-button" type="button" onClick={startNewConversation}>{t.newConversation}</button></div>{historyLoading ? <p className="history-empty">{t.loadingHistory}</p> : historyError ? <p className="history-empty history-empty--error">{t.historyLoadError}</p> : conversations.length === 0 ? <p className="history-empty">{t.emptyHistory}</p> : <div className="history-list">{conversations.map((item) => <button className={`history-item${item.id === conversationId ? ' history-item--active' : ''}`} type="button" key={item.id} onClick={() => openConversation(item.id)}><span>{item.first_question || t.conversation}</span><small>{item.language.toUpperCase()} · {item.message_count}</small></button>)}</div>}</section>}
          <Conversation messages={messages} language={language} emptyTitle={t.emptyTitle} emptyText={t.emptyText} speech={speech} thinking={chatLoading} thinkingLabel={t.thinking} correctLabel={t.correctDetails} onEditSaved={openCorrectionDialog} />
          <div className="composer-area">{chatError && <p className="chat-error" role="alert">{chatError}</p>}<MessageComposer t={t} draft={draft} setDraft={setDraft} onSubmit={submitQuestion} recognition={recognition} voiceNotice={voiceNotice} clearVoiceNotice={() => setVoiceNotice('')} isLoading={chatLoading} /><p className="privacy-note"><LockIcon />{t.privacy}</p></div>
        </section>}
        {page==='tracker' && <FertilizerTracker t={t} onSaved={()=>setDataVersion((v)=>v+1)} />}
        {page==='records' && <MyRecords t={t} onChanged={()=>setDataVersion((v)=>v+1)} />}
        {page==='dashboard' && <ReportsDashboard key={dataVersion} t={t} />}
        <RecordConfirmDialog draft={recordDraft} t={t} onConfirm={confirmAndSaveRecord} onCancel={() => setRecordDraft(null)} />
        <footer className="footer-note">{t.footer}</footer>
      </main>
    </div>
  );
}

function LeafIcon() {
  return <svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M20.5 3.5C11 3.5 5 6.6 5 13.3c0 3 1.8 5.2 4.6 5.2 6.6 0 9.4-7 10.9-15Z" stroke="currentColor" strokeWidth="1.7" strokeLinejoin="round"/><path d="M3.5 21c2.3-4.4 5.4-7.6 10.2-10.6" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round"/></svg>;
}
function LockIcon() {
  return <svg viewBox="0 0 16 16" fill="none" aria-hidden="true"><rect x="3" y="7" width="10" height="7" rx="1.5" stroke="currentColor" strokeWidth="1.3"/><path d="M5.2 7V4.8a2.8 2.8 0 0 1 5.6 0V7" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round"/></svg>;
}
