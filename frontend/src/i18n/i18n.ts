import zhTW from './locales/zh-TW.json';
import enUS from './locales/en-US.json';

export type Locale = 'zh-TW' | 'en-US';
const catalogs: Record<Locale, Record<string, string>> = {
  'zh-TW': zhTW,
  'en-US': enUS
};

const languageLabels: Partial<Record<Locale, string>> = {
  'zh-TW': '繁體中文',
  'en-US': 'English',
};

let locale: Locale = (localStorage.getItem('music-remote-locale') as Locale) || 'zh-TW';
if (!(locale in catalogs)) locale = 'zh-TW';

export function getLang(loc: Locale): string {
  return loc === 'zh-TW' ? 'zh-Hant' : loc;
}

export function getLocale(): Locale { return locale; }
export function setLocale(next: Locale): void {
  locale = next; localStorage.setItem('music-remote-locale', next);
  document.documentElement.lang = getLang(next);
  translateDOM();
}
export function t(key: string): string {
  return catalogs[locale][key] ?? catalogs['zh-TW'][key] ?? key;
}
export function translateDOM(root: ParentNode = document): void {
  root.querySelectorAll<HTMLElement>('[data-i18n]').forEach(el => { el.textContent = t(el.dataset.i18n || ''); });
  root.querySelectorAll<HTMLInputElement>('[data-i18n-placeholder]').forEach(el => { el.placeholder = t(el.dataset.i18nPlaceholder || ''); });
  const selector = root.querySelector<HTMLSelectElement>('#language-select');
  if (selector) {
    // 檢查是否已經有選項，如果沒有（例如剛從 HTML template 渲染出來），則根據 catalogs 動態生成
    const localeKeys = Object.keys(catalogs) as Locale[];
    
    // 如果目前沒有任何 option，或者目前的選項數量與配置不符，就重新建立
    if (selector.options.length === 0 || selector.options.length !== localeKeys.length) {
      selector.innerHTML = ''; // 清空舊有的（如果有的話）
      localeKeys.forEach(loc => {
        const opt = document.createElement('option');
        opt.value = loc;
        opt.textContent = languageLabels[loc] || loc; 
        selector.appendChild(opt);
      });
    }
    
    // 設定目前的語言值
    selector.value = locale;
  }
}
