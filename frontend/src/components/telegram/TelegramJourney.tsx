import './telegramExperience.css';

/** Presentation only: progress is always derived from server-confirmed identity and grants. */
export function TelegramJourney({stage}: {stage: 0 | 1 | 2}) {
  return <ol className="tg-journey" aria-label="Telegram connection progress">
    {['Connect privately', 'Administrator review', 'Use your dashboard'].map((label, index) =>
      <li key={label} aria-current={index === stage ? 'step' : undefined} data-complete={index < stage}>
        <span className="tg-journey-number" aria-hidden="true">{index < stage ? '✓' : index + 1}</span>
        <span>{label}</span>
      </li>)}
  </ol>;
}
