// Original ten locale catalogs are retained in web/locales. TripStep-specific
// interface strings use this offline extension; unlocalized details fall back to English.
export const languages=[{code:'en',name:'English',voice:'en-US'},{code:'zh',name:'中文',voice:'zh-CN'},
 {code:'es',name:'Español',voice:'es-ES'},{code:'hi',name:'हिन्दी',voice:'hi-IN'},
 {code:'ar',name:'العربية',voice:'ar-SA'},{code:'pt',name:'Português',voice:'pt-BR'},
 {code:'fr',name:'Français',voice:'fr-FR'},{code:'ru',name:'Русский',voice:'ru-RU'},
 {code:'ja',name:'日本語',voice:'ja-JP'},{code:'ko',name:'한국어',voice:'ko-KR'}]
export const catalogs={}
export async function loadCatalogs(){
 const responses=await Promise.allSettled(languages.map(async l=>[l.code,await fetch('/locales/'+l.code+'.json').then(r=>r.json())]))
 for(const r of responses)if(r.status==='fulfilled')catalogs[r.value[0]]=r.value[1]
 const extra=await fetch('/locales/tripstep.json').then(r=>r.json());for(const l of languages)catalogs[l.code]={...catalogs[l.code],...extra[l.code]}
}
export function translate(lang,en,zh){if(lang==='zh')return zh||en;if(lang==='en')return en;return catalogs[lang]?.[en]||en}
