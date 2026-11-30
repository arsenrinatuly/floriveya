import messages from '../marketplace/ui_translations.json';

export const languages = [
  { code: 'ru', name: 'Русский', short: 'RU' },
  { code: 'kk', name: 'Қазақша', short: 'ҚАЗ' },
  { code: 'en', name: 'English', short: 'EN' },
];

export const locale = document.documentElement.lang;
export const formatLocale = { ru: 'ru-KZ', kk: 'kk-KZ', en: 'en-GB' }[locale] ?? 'ru-KZ';
export const t = (message) => messages[locale]?.[message] ?? message;

export function languageHref(code) {
  const url = new URL(location.href);
  url.searchParams.set('lang', code);
  return url.pathname + url.search + url.hash;
}
