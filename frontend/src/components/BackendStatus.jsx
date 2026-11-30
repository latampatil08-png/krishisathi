import { connectionCopy } from '../i18n.js';

export default function BackendStatus({ health, onRetry, label, retryLabel, language }) {
  const stateLabels = connectionCopy[language];
  return (
    <div className={`backend-status backend-status--${health.state}`} aria-live="polite">
      <span className="backend-status__dot" />
      <span>{label}: {health.state === 'checking' ? stateLabels.checking : health.state === 'connected' ? stateLabels.online : stateLabels.offline}</span>
      {health.state === 'error' && <button className="text-button" type="button" onClick={onRetry} title={health.error}>{retryLabel}</button>}
    </div>
  );
}
