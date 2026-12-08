// Read text aloud: server voice first (/api/tts, natural Microsoft voices),
// then the browser's own voice for that language. onFail() runs if neither works.
let current=null

function browserVoice(lang){
  if(!('speechSynthesis'in window))return null
  const want=lang.toLowerCase().replace('_','-'),base=want.split('-')[0]
  const voices=window.speechSynthesis.getVoices().map(v=>[v,v.lang.toLowerCase().replace('_','-')])
  return (voices.find(([,l])=>l===want)||voices.find(([,l])=>l.split('-')[0]===base)||[])[0]||null
}

function speakInBrowser(text,lang){
  const voice=browserVoice(lang)
  if(!voice)return false
  window.speechSynthesis.cancel()
  const utterance=new SpeechSynthesisUtterance(text)
  utterance.lang=voice.lang;utterance.voice=voice;utterance.rate=.9
  window.speechSynthesis.speak(utterance)
  return true
}

// Chrome fills the voice list asynchronously.
if('speechSynthesis'in window){window.speechSynthesis.getVoices();window.speechSynthesis.addEventListener?.('voiceschanged',()=>window.speechSynthesis.getVoices())}

export function stopAloud(){
  if(current){current.pause();current=null}
  if('speechSynthesis'in window)window.speechSynthesis.cancel()
}

export function readAloud(text,lang='zh-CN',onFail=()=>{}){
  stopAloud()
  if(!text?.trim())return
  // Create and play the Audio element inside the click handler, so phones allow playback.
  const audio=new Audio('/api/tts?'+new URLSearchParams({text:text.trim().slice(0,400),lang}))
  current=audio
  let fellBack=false
  const fallback=()=>{if(fellBack||current!==audio)return;fellBack=true;current=null;if(!speakInBrowser(text,lang))onFail()}
  audio.addEventListener('error',fallback,{once:true})
  audio.play().catch(e=>{if(e?.name!=='AbortError')fallback()})
}
