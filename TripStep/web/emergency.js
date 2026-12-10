// Emergency numbers and fixed Chinese phrases. Built here, never by a model, and they work offline.

export const NUMBERS = [
  { number: '110', en: 'Police', zh: '报警' },
  { number: '120', en: 'Ambulance', zh: '急救' },
  { number: '119', en: 'Fire', zh: '火警' },
]

export const NUMBERS_NOTE = {
  en: 'Free from any phone, nationwide. In Shanghai, 110 answers in English and seven other languages, and 119 and 120 in English.',
  zh: '全国通用，免费拨打。上海的 110 提供英语等八种外语服务，119 和 120 提供英语服务。',
  checked: '2026-12-10',
  sources: [
    { title: 'Beijing government · Emergency Numbers', url: 'https://english.beijing.gov.cn/travellinginbeijing/quickguideontravelservices/traveltips/202108/t20210811_2466839.html', date: '2023-04-12' },
    { title: 'Shanghai government · What to do in an emergency', url: 'https://english.shanghai.gov.cn/en-EmergencyNumbers/20241210/cbc5280b9f96440a93234bfc5e0c1023.html', date: null },
  ],
}

// home: the saved hotel {name, name_en, address}; allergies: [[code, en, zh]] the visitor said they have.
export function phrases(home, allergies = []) {
  const list = [
    { id: 'help', zh: '请帮帮我，我不会说中文。', en: 'Please help me. I do not speak Chinese.' },
    { id: 'ambulance', zh: '请帮我打 120 叫救护车。', en: 'Please call 120 for an ambulance for me.' },
    { id: 'police', zh: '请帮我打 110 报警。', en: 'Please call 110 (the police) for me.' },
    { id: 'hospital', zh: '请问最近的医院在哪里？', en: 'Where is the nearest hospital?' },
  ]
  if (allergies.length) {
    list.push({ id: 'allergy', zh: `我对${allergies.map(a => a[2]).join('、')}严重过敏，需要马上看医生。`,
      en: `I have a severe allergy to ${allergies.map(a => a[1].toLowerCase()).join(', ')} and need a doctor now.` })
  }
  list.push(home?.name
    ? { id: 'lost', zh: `我迷路了，请帮我回到：${home.name}${home.address ? '（' + home.address + '）' : ''}。`,
        en: `I am lost. Please help me get back to ${home.name_en || home.name}.` }
    : { id: 'lost', zh: '我迷路了，请帮帮我。', en: 'I am lost. Please help me.' })
  list.push(
    { id: 'passport', zh: '我的护照丢了，请问最近的派出所在哪里？', en: 'I lost my passport. Where is the nearest police station?' },
    { id: 'english', zh: '请问这里有人会说英语吗？', en: 'Does anyone here speak English?' },
  )
  return list
}
