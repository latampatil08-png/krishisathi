import { LANGUAGES } from '../i18n.js';

export default function LanguagePicker({ value, onChange }) {
  return (
    <select id="language-select" className="language-select" value={value} onChange={(event) => onChange(event.target.value)}>
      {LANGUAGES.map((language) => <option key={language.code} value={language.code}>{language.nativeName} · {language.name}</option>)}
    </select>
  );
}
