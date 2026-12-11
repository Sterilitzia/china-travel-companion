import {ref,reactive,computed,watch,onMounted,onUpdated,onBeforeUnmount,nextTick} from './vendor/vue.esm-browser.prod.js'
import {readAloud,stopAloud,prepareAloud} from './voice.js'
import {NUMBERS,NUMBERS_NOTE,phrases} from './emergency.js'
import {listen,listenProblem} from './listen.js'

const folder='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M3 6a2 2 0 0 1 2-2h5l2 2h7a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/></svg>'
const mic='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="2" width="6" height="12" rx="3"/><path d="M5 10v2a7 7 0 0 0 14 0v-2M12 19v3m-4 0h8"/></svg>'
const cardIcon='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="5" width="20" height="14" rx="2"/><path d="M2 10h20M6 15h4"/></svg>'
const walkIcon='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="13" cy="4" r="2"/><path d="M9 21l2-6 3 3v3m-5-9l2-3 3 1 2 3h2M11 9l-1 5"/></svg>'
const trainIcon='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="5" y="3" width="14" height="14" rx="3"/><path d="M5 11h14M9 21l-2-3m8 3l2-3"/><circle cx="9" cy="14" r=".6"/><circle cx="15" cy="14" r=".6"/></svg>'
const busIcon='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="4" y="3" width="16" height="15" rx="3"/><path d="M4 11h16M7 21v-3m10 3v-3"/><circle cx="8" cy="15" r=".6"/><circle cx="16" cy="15" r=".6"/></svg>'
const taxiIcon='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M5 17h14v-5l-2-5H7l-2 5zM5 12h14M9 4h6v3M7 17v2m10-2v2"/><circle cx="8" cy="14.5" r=".6"/><circle cx="16" cy="14.5" r=".6"/></svg>'
const sosIcon='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3l9 16H3z"/><path d="M12 10v4M12 17h.01"/></svg>'
const homeIcon='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 11l9-7 9 7"/><path d="M5 10v10h5v-6h4v6h5V10"/></svg>'
const HOME_WORDS=/\b(take me (back )?home|back to (my |the )?hotel|go(ing)? (back )?(home|to (my|the) hotel)|return to (my |the )?hotel)\b|回酒店|回家|回住处|回宾馆/i
const speakerIcon='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M11 5L6 9H3v6h3l5 4zM15.5 8.5a5 5 0 0 1 0 7M18.5 5.5a9 9 0 0 1 0 13"/></svg>'
const languageVoices={en:'en-US',zh:'zh-CN',es:'es-ES',hi:'hi-IN',ar:'ar-SA',pt:'pt-BR',fr:'fr-FR',ru:'ru-RU',ja:'ja-JP',ko:'ko-KR'}
const phoneIcon='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="6" y="2.5" width="12" height="19" rx="2.5"/><path d="M10.5 18.5h3"/></svg>'
// A screenshot with English labels laid over the Chinese text and a ring on the next thing to tap.
// Box coordinates are fractions of the image. Each label covers its Chinese text, may grow only until it would reach the
// next text below or to the right, and shrinks until the English fits. Text too small to read that way becomes a
// highlighted spot; in the full-screen view (interactive) tapping any label shows the original and the full English.
const ShotFrame={name:'ShotFrame',props:['shot','image','original','maxh','zoom','interactive'],setup(props){
 const ratio=()=>props.shot.height/props.shot.width
 const pct=v=>(v*100).toFixed(2)+'%'
 const frame=()=>({aspectRatio:props.shot.width+' / '+props.shot.height,width:props.maxh?'min(100%, calc('+props.maxh+' * '+(1/ratio()).toFixed(4)+'))':((props.zoom||1)*100)+'%',maxWidth:props.maxh?undefined:(props.zoom||1)>1?'none':'520px'})
 const labels=()=>props.original?[]:props.shot.boxes.filter(b=>b.en&&!b.icon)
 function room(b){const [x0,y0,x1,y1]=b.box;let down=1-y0,right=1-x0
  for(const o of props.shot.boxes){if(o===b||o.icon)continue;const [a0,c0,a1,c1]=o.box
   if(a0<x1&&a1>x0&&c0>=y0+(y1-y0)*0.5)down=Math.min(down,c0-y0)
   if(c0<y1&&c1>y0&&a0>=x1-(x1-x0)*0.1)right=Math.min(right,a0-x0)}
  return {down,right}}
 const label=b=>{const [x0,y0,x1,y1]=b.box,w=x1-x0,h=(y1-y0)*ratio(),r=room(b)
  const width=Math.max(w,Math.min(Math.max(w*1.15,h*5),r.right-0.006,1-x0))  // free space to the right is safe to use
  return {left:pct(x0),top:pct(y0),width:pct(width),minHeight:pct(y1-y0)}}
 const sizes=b=>{const h=(b.box[3]-b.box[1])*ratio(),down=room(b).down*ratio();return {h:h.toFixed(5),room:Math.max(h,Math.min(h*1.7,down-0.004)).toFixed(5)}}
 const target=()=>{const id=props.shot.step?.box;return id?props.shot.boxes.find(b=>b.id===id):null}
 const ring=b=>({left:'calc('+pct(b.box[0])+' - 7px)',top:'calc('+pct(b.box[1])+' - 7px)',width:'calc('+pct(b.box[2]-b.box[0])+' + 14px)',height:'calc('+pct(b.box[3]-b.box[1])+' + 14px)'})
 const peek=ref(null)
 function tap(b){if(props.interactive)peek.value=peek.value===b?null:b}
 const el=ref(null);let observer=null
 function fit(){const root=el.value;if(!root)return;const W=root.clientWidth;for(const s of root.querySelectorAll('.shot-label')){const h=parseFloat(s.dataset.h)*W,maxH=parseFloat(s.dataset.room)*W;s.classList.remove('tiny');let fs=Math.min(Math.max(h*0.78,6),22);s.style.fontSize=fs+'px';while(fs>5&&(s.scrollWidth>s.clientWidth+1||s.scrollHeight>maxH+1)){fs=Math.max(5,fs*0.9);s.style.fontSize=fs+'px'}if(fs<6.5||s.scrollHeight>maxH+2)s.classList.add('tiny')}}
 onMounted(()=>{fit();if(window.ResizeObserver){observer=new ResizeObserver(fit);observer.observe(el.value)}});onUpdated(fit);onBeforeUnmount(()=>observer?.disconnect())
 return {frame,labels,label,sizes,target,ring,el,peek,tap}},
 template:`<div ref="el" class="shot-frame" :class="{live:interactive}" :style="frame()" @click="peek=null"><img :src="image" alt="" draggable="false"><span v-for="b in labels()" :key="b.id" class="shot-label" :class="{on:peek===b}" :style="label(b)" :data-h="sizes(b).h" :data-room="sizes(b).room" :title="b.text" @click.stop="tap(b)">{{b.en}}</span><span v-if="target()" class="shot-target" :style="ring(target())"><i></i></span><div v-if="peek" class="shot-peek" role="status" @click.stop="peek=null"><b lang="zh">{{peek.text}}</b><span>{{peek.en}}</span></div></div>`}
export default {name:'TravelChat',components:{ShotFrame},props:['lang','user','initialText','initialScenario','initialFile'],emits:['auth','advanced','home'],setup(props,{emit}){
 const input=ref(''),messages=ref([]),state=ref({}),task=ref(null),busy=ref(false),error=ref(''),showDetails=ref(false),recording=ref(false),transcribing=ref(false),imageBusy=ref(false),pendingLogin=ref(false),autoCreate=ref(true),staffDiscussed=ref(false),lastStaff=ref('')
 const candidate=reactive({name:'',cost:null,minutes:null,payments:[],known_allergens:[],step_free:null,note:''}),candidateField=ref(''),origin=ref(null),destination=ref(null),pendingMap=ref(''),searchKeyword=ref(''),scrollbox=ref(null),fileInput=ref(null),speaking=ref(false)
 let lastUser=props.user?.id||'guest',ignoreAuth=false
 const t=(en,zh)=>props.lang==='zh'?zh:en
 const getKey=()=>`tripstep-chat-v2-${props.user?.id||'guest'}`
 function save(){try{localStorage.setItem(getKey(),JSON.stringify({messages:messages.value.slice(-100),state:state.value,task:task.value,candidate:{...candidate},candidateField:candidateField.value,origin:origin.value,destination:destination.value,pendingMap:pendingMap.value,staffDiscussed:staffDiscussed.value,lastStaff:lastStaff.value}))}catch{}}
 function restore(){try{const v=JSON.parse(localStorage.getItem(getKey())||'null');if(v){messages.value=v.messages||[];state.value=v.state||{};task.value=v.task||null;Object.assign(candidate,v.candidate||{});candidateField.value=v.candidateField||'';origin.value=v.origin||null;destination.value=v.destination||null;pendingMap.value=v.pendingMap||'';staffDiscussed.value=!!v.staffDiscussed;lastStaff.value=v.lastStaff||'';return true}}catch{}return false}
 function scroll(){nextTick(()=>{if(scrollbox.value)scrollbox.value.scrollTo({top:scrollbox.value.scrollHeight,behavior:'smooth'})})}
 function add(role,text,extra={}){messages.value.push({id:crypto.randomUUID(),role,text,...extra});save();scroll()}
 function reply(en,zh,extra={}){add('assistant',t(en,zh),extra)}
 async function api(path,options={}){let response;try{response=await fetch(path,{credentials:'same-origin',...options,headers:{'Content-Type':'application/json',...options.headers}})}catch{const e=Error(navigator.onLine?t('Cannot reach the TripStep server.','连不上 TripStep 服务器。'):t('You are offline.','现在没有网络。'));e.offline=true;throw e}const data=await response.json();if(!response.ok)throw Error(typeof data.detail==='string'?oneLanguage(data.detail):JSON.stringify(data.detail));return data}
 function oneLanguage(msg){const m=msg.match(/^(.*\S)\s+\/\s+(\S*[\u4e00-\u9fff][\s\S]*)$/);return m?t(m[1],m[2]):msg}  // server errors come as "English / 中文"
 function summary(){const s=state.value,lines=[];if(s.scenario)lines.push(t('Task: ','场景：')+({food:t('Food','点餐'),ticket:t('Tickets','购票'),transport:t('Transport','交通')}[s.scenario]||s.scenario));if(s.city)lines.push(t('City: ','城市：')+t(s.city_en||s.city,s.city));if(s.near)lines.push(t('Near: ','附近：')+s.near);if(s.origin)lines.push(t('From: ','起点：')+t(s.origin_en||s.origin,s.origin));if(s.destination)lines.push(t('To: ','终点：')+t(s.destination_en||s.destination,s.destination));if(s.budget!=null)lines.push(t('Total budget: CNY ','总预算：')+s.budget+(props.lang==='zh'?' 元':''));if(s.time_limit!=null)lines.push(t('Time: ','时间：')+s.time_limit+t(' min',' 分钟'));if(s.guests!=null)lines.push(t('Guests: ','人数：')+s.guests);if(s.allergy_known)lines.push(t('Allergies: ','过敏原：')+(s.allergies.length?s.allergies.map(a=>({peanut:t('peanut','花生'),shellfish:t('shellfish','虾贝类'),milk:t('milk','乳制品'),egg:t('egg','鸡蛋'),soy:t('soy','大豆'),gluten:t('gluten','麸质'),sesame:t('sesame','芝麻'),tree_nut:t('tree nuts','坚果')}[a]||a)).join('、'):t('none reported','用户表示没有')));if(s.pork_free_guests)lines.push(t('Guests avoiding pork: ','不吃猪肉人数：')+s.pork_free_guests);if(s.diet_known)lines.push(t('Diet: ','饮食要求：')+(s.dietary.length?s.dietary.map(d=>({vegetarian:t('vegetarian','素食'),vegan:t('vegan','纯素'),no_pork:t('no pork','不吃猪肉'),halal_confirmation:t('halal verification','清真需核实')}[d]||d)).join('、'):t('none reported','用户表示没有')));if(s.payments?.length)lines.push(t('Payment: ','支付方式：')+s.payments.join(' / '));if(s.cash!=null)lines.push(t('Cash: CNY ','现金：')+s.cash+(props.lang==='zh'?' 元':''));if(s.step_free)lines.push(t('Step-free access needed','需要无障碍通行'));if(s.passport!=null)lines.push(t('Passport: ','护照：')+(s.passport?t('on hand','已持有'):t('not on hand','未持有')));return lines}
 async function process(text,existing=null){
  const data=existing||await api('/api/chat/turn',{method:'POST',body:JSON.stringify({text,state:state.value,language:props.lang})});
  if(data.switched){const pending=['AWAITING_USER_ACTION','AWAITING_RECONCILIATION'].includes(task.value?.state);task.value=null;Object.assign(candidate,{name:'',cost:null,minutes:null,payments:[],known_allergens:[],step_free:null,note:''});candidateField.value='';origin.value=null;destination.value=null;pendingMap.value='';pendingLogin.value=false;staffDiscussed.value=false;lastStaff.value='';reply(pending?'I have switched to your new request. The previous payment or action may still need checking; switching does not cancel it.':'I have switched to your new request. The previous task is paused.','已切换到新需求。'+(pending?'之前的操作或扣款可能仍需核实，切换不会取消它。':'之前的任务已暂停。'))}
  state.value=data.state;add('assistant',props.lang==='zh'?data.message_zh:data.message_en,data.mode==='order_card'?{card:data.card,orderCard:true,order:data.order,findNear:data.search_now?null:data.search_keyword}:{summary:summary(),sourceUrl:data.source_url,sourceChecked:data.source_checked})
  if(data.mode==='order_card'&&data.search_now)await findNear(data.search_keyword)
  if(data.mode==='food_nearby')await findNear(data.search_keyword)
  if(data.mode==='food_search')await mapSearch(state.value.near?'food_origin':'candidate',state.value.near|| (state.value.dietary?.includes('vegetarian')?'素食餐厅':'餐厅'))
  if(data.ready){if(state.value.scenario==='transport'){await mapSearch('origin',state.value.origin)}else if(!task.value&&autoCreate.value){if(props.user)await createTask();else{pendingLogin.value=true;reply('Sign in to save this task and continue. Your conversation will remain here.','登录后可以保存任务并继续，当前对话会保留。',{action:'login'})}}}
 }
 async function createTask(){
  const s=state.value;if(!props.user){pendingLogin.value=true;emit('auth');return}
  const profile={language:props.lang,city:s.city||'',budget:s.budget,time_limit:s.time_limit,guests:s.guests,allergies:s.allergies,dietary:s.dietary,payments:s.payments,cash:s.cash??0,passport:s.passport??false,step_free:!!s.step_free}
  const saved=await api('/api/live/tasks',{method:'POST',body:JSON.stringify({text:s.request,profile,scenario:s.scenario,use_llm:false,conversation_confirmed:true})});task.value=saved;save()
  if(saved.state==='NEEDS_INFO'){reply('I need to clarify the request before making a plan.','需求还有不明确的地方，请先澄清。');return}
  if(candidate.name){reply('Task saved. I have noted “'+candidate.name+'”.','任务已保存，已记下“'+candidate.name+'”。');candidateField.value='cost';await candidateQuestion()}
  else{reply('Task saved. Tell me the real restaurant, dish, venue or ticket option you want to check. You can also search AMap.','任务已保存。请告诉我你想核对的真实商家、菜品、场馆或票务方案，也可以搜索高德地图。',{action:'search_candidate'});candidateField.value='name'}
  save()
 }
 async function mapSearch(kind,keyword){
  if(!keyword){reply('What place should I search for?','想搜索哪个地点？');return}
  const city=state.value.city;if(!city){reply('Which city should I search in?','请先告诉我搜索城市。');return}
  pendingMap.value=kind;searchKeyword.value=keyword;const shown=(kind==='origin'&&state.value.origin===keyword&&state.value.origin_en)||(kind==='destination'&&state.value.destination===keyword&&state.value.destination_en)||keyword;reply('Searching the map for “'+shown+'”…','正在高德地图搜索“'+keyword+'”……')
  try{const data=await api('/api/chat/places?'+new URLSearchParams({keyword,city,lang:props.lang}));let places=(data.places||[]).filter(p=>p.location);if(kind==='food_origin'){const exact=places.filter(p=>p.name===keyword||p.name===city+keyword);if(exact.length)places=exact}places=places.slice(0,5);if(!places.length){reply('No matching locations were returned. Please try a more specific name.','没有查到匹配地点，请换一个更具体的名称。');return}if(data.terminals)reply('Which terminal? It is on your ticket or booking (for example T2).','哪个航站楼？机票或订单上有写（例如 T2）。',{places,placeKind:kind});else reply('Please choose the correct location.','请选择正确的地点。',{places,placeKind:kind})}catch(e){reply('Map search is unavailable: '+e.message,'地图搜索暂时不可用：'+e.message)}
 }
 async function choosePlace(kind,place){
  add('user',placeName(place)+(placeAddress(place)?' · '+placeAddress(place):''))
  if(kind==='food_origin'){await nearbyFood(place)}
  else if(kind==='home'){keepHome(place);reply('Saved '+placeName(place)+' as your hotel. Tap “Take me home” any time.','已把'+placeName(place)+'设为你的酒店，随时点“带我回酒店”。');await takeMeHome()}
  else if(kind==='origin'){origin.value=place;await mapSearch('destination',state.value.destination)}
  else if(kind==='destination'){destination.value=place;reply('Choose a travel mode to look up routes.','请选择出行方式，我来查询路线。',{action:'route_modes'})}
  else{candidate.name=place.name+(typeof place.address==='string'&&place.address?' · '+place.address:'');staffDiscussed.value=false;lastStaff.value='';if(!task.value){if(state.value.extra_allergy){reply('I could not identify the allergen. Please name it before using a food communication card, and ask staff for help.','我没有识别出具体过敏原，请先说明过敏食物并向工作人员求助，再使用餐饮沟通卡。');return}reply('Selected: '+candidate.name+'. The map has not verified price, menu, opening hours or dietary safety. Please check with the restaurant.','已选：'+candidate.name+'。地图没有核实价格、菜单、营业时间或饮食要求，请向餐厅核实。',{card:foodCard()})}else{candidateField.value='cost';reply('What is the confirmed price per person in CNY?','这项服务每人多少钱？请填写人民币金额。')}}
  save()
 }
 function foodCard(){
  const s=state.value,az=(s.allergies||[]).map(a=>({peanut:'花生',shellfish:'虾贝类',milk:'乳制品',egg:'鸡蛋',soy:'大豆',gluten:'小麦和麸质',sesame:'芝麻',tree_nut:'坚果',fish:'鱼',seafood:'海鲜'}[a]||a)).join('、'),ae=(s.allergies||[]).join(', ')
  let zh='您好，请问您这里的菜单和价格是多少？',en='Hello, could you show me the menu and prices? '
  if(s.guests){zh+='我们共'+s.guests+'人。';en+='There are '+s.guests+' of us. '}
  if(s.budget!=null){zh+='总预算'+s.budget+'元。';en+='Our total budget is CNY '+s.budget+'. '}
  if(s.time_limit!=null){zh+='我们有'+s.time_limit+'分钟，请问来得及吗？';en+='We have '+s.time_limit+' minutes; is that enough time? '}
  if(s.dietary?.includes('no_pork')){zh+=(s.pork_free_guests?'其中'+s.pork_free_guests+'人':'有客人')+'不吃猪肉，请推荐不含猪肉的菜，并确认汤底和酱料不含猪肉。';en+=(s.pork_free_guests?s.pork_free_guests+' of us':'Some of us')+' do not eat pork. Please recommend dishes without pork, including in sauces and broth. '}
  if(s.dietary?.includes('vegetarian')||s.dietary?.includes('vegan')){zh+='请推荐符合素食要求的菜，并确认配料和酱料。';en+='Please recommend vegetarian dishes and check the ingredients and sauces. '}
  if(ae){zh+='我对'+az+'过敏，请核实所有食材及共用设备的交叉接触；不确定时请不要制作。';en+='I have allergies ('+ae+'). Please check all ingredients and cross-contact from shared equipment; if unsure, please do not prepare it.'}
  return {zh,en}
 }
 const nearKeyword=ref('')
 // Food or a drink near the visitor: the named place if they gave one, else the phone's location. Never "which city?".
 async function findNear(keyword){
  const s=state.value
  if(s.near&&s.city){nearKeyword.value=keyword;await mapSearch('food_origin',s.near);return}
  busy.value=true;let here=null,why=''
  try{here=await locate()}catch(e){why=e?.code===1?t('Location permission was denied.','没有获得定位权限。'):(e?.message||'')}
  busy.value=false
  if(here){await nearbyFood(here,keyword);return}
  state.value={...state.value,awaiting:'near',food_search_offered:false};nearKeyword.value=keyword;save()
  reply((why?why+' ':'')+'Where are you? Name a street, a station or a landmark near you.',(why?why:'')+'你在哪里？说一个附近的路名、地铁站或地标就行。')
 }
 // Same lines as backend/quick_order.py render(): the card is redrawn when a sugar or ice button is tapped.
 function renderOrder(o){const zh=['您好，我想要：'],en=['Hello, I would like:'];for(const i of o.items){const p=[i.sugar,i.ice].filter(Boolean).concat(i.options||[]);zh.push(i.zh+(p.length?'（'+p.map(x=>x[0]).join('，')+'）':'')+' × '+i.qty);en.push(i.en+(p.length?' ('+p.map(x=>x[1]).join(', ')+')':'')+' × '+i.qty)}return {zh:[...zh,...o.notes.zh,'谢谢！'].join('\n'),en:[...en,...o.notes.en,'Thank you!'].join('\n')}}
 function pickChoice(m,i,kind,c){
  const it=m.order.items[i];it[kind]=it[kind]?.[0]===c.zh?null:[c.zh,c.en]  // tap again to take the choice off
  m.card=renderOrder(m.order)
  state.value={...state.value,order:JSON.parse(JSON.stringify({items:m.order.items,notes:m.order.notes}))};save()
 }
 async function nearbyFood(place,wanted=''){
  const keyword=wanted||nearKeyword.value||(state.value.dietary?.includes('vegetarian')?'素食餐厅':'餐厅');nearKeyword.value=''
  const mine=place.name==='当前位置',where=mine?t('you','你'):t(place.name_en||place.name,place.name),what={'餐厅':t('restaurants','餐厅'),'素食餐厅':t('vegetarian restaurants','素食餐厅'),'奶茶':t('bubble tea shops','奶茶店'),'咖啡':t('coffee shops','咖啡店'),'饮品':t('drink shops','饮品店'),'便利店':t('convenience stores','便利店'),'早餐':t('breakfast places','早餐店')}[keyword]||keyword
  reply('Searching for '+what+' within 3 km of '+where+'. Distances are straight-line estimates.','正在搜索'+where+(mine?'附近':'')+' 3 公里内的'+what+'，距离为直线估计。')
  try{const data=await api('/api/chat/nearby?'+new URLSearchParams({keyword,location:place.location,lang:props.lang}));const places=(data.places||[]).filter(p=>p.location).slice(0,5);if(!places.length){reply('No matching places were returned within 3 km. Try another area; I will not silently widen your location requirement.','3 公里内没有查到匹配地点。可以换一个地点，我不会擅自扩大范围。');return}reply('Choose a place. Menu, price, hours and allergy safety are not verified.','请选择地点。菜单、价格、营业时间和过敏安全尚未核实。',{places,placeKind:'candidate'})}catch(e){reply('Nearby search is unavailable: '+e.message,'附近搜索暂时不可用：'+e.message)}
 }
 async function modelAnswer(text,staff,fallback){
  const history=messages.value.filter(m=>(m.role==='user'||m.role==='assistant')&&typeof m.text==='string').slice(-8).map(m=>({role:m.role,text:m.text.slice(0,1200)}))
  let result
  try{result=await api('/api/chat/assist',{method:'POST',body:JSON.stringify({text,state:state.value,place:candidate.name,last_staff:staff||'',history})})}catch{result={available:false,reason:'model_unavailable'}}
  if(result.available){
   let en=result.answer_en,zh=result.answer_zh
   if(fallback){en+='\n\n'+fallback.message_en;zh+='\n\n'+fallback.message_zh}
   else if(state.value.dietary?.includes('no_pork')){en+='\n\nFor anyone avoiding pork, check dishes, sauces and broth with staff.';zh+='\n\n请为不吃猪肉的客人向店员核实菜品、酱料和汤底。'}
   if(!fallback&&(state.value.allergies?.length||state.value.extra_allergy)){en+=' Check all ingredients and shared equipment with staff; if uncertain, choose another option.';zh+=' 请向店员核实所有食材和共用设备；不能确认时请选择其他方案。'}
   reply(en,zh,{card:fallback?.card,summary:summary(),aiSource:'model'});return true
  }
  if(fallback){reply(fallback.message_en,fallback.message_zh,{card:fallback.card,summary:summary(),aiSource:result.reason==='rate_limited'?'rate_limited':'fallback'});return true}
  reply('The language model is unavailable right now. I can still use the local rules; please paste the staff reply again or try later.','大模型当前不可用。我仍可使用本地规则；请重新粘贴店员回复，或稍后再试。',{aiSource:result.reason==='rate_limited'?'rate_limited':'fallback'});return true
 }
 async function interpretStaff(text){
  if(state.value.scenario!=='food'||(!candidate.name&&!state.value.food_search_offered))return false
  if(!candidate.name){if(/(?:预算|budget).{0,12}(?:改|调整|change|update|\d)|(?:改|调整|change|update).{0,12}(?:预算|budget|时间|time)|^(?:no pork|pork cannot eat|不吃猪肉|不能吃猪肉)[.!。！ ]*$/i.test(text.trim()))return false;return await modelAnswer(text,'',null)}
  if(staffDiscussed.value&&/^(yes|yes please|confirm|好|好的|要|点|确认)[.!。！ ]*$/i.test(text.trim())){reply('I cannot place the order. Please first confirm the ingredients, vegetarian requirements and any allergy cross-contact with staff; then order directly if you decide to proceed.','我无法代为下单。请先向工作人员确认食材、素食要求及过敏交叉接触；确认后如果你决定点餐，请直接告诉店员。');return true}
  const recall=/\b(?:what|repeat|translate|explain)\b.*\b(?:restaurant|staff|waiter|they|said|say)\b|(?:店员|服务员|商家).{0,8}(?:说了什么|说什么|刚才说)|翻译.*(?:回复|店员)/i.test(text)
  if(recall&&!lastStaff.value){reply('I do not have a restaurant reply to recall yet. Please paste what they said.','我还没有可回顾的店员回复，请粘贴店员说的话。');return true}
  const userRestriction=/^(?:pork\s+(?:cannot|can.t|can not)\s+eat|(?:i|we)\s+(?:cannot|can.t|don.t|do not)\s+eat\s+pork|no pork|不吃猪肉|不能吃猪肉)[.!。！ ]*$/i.test(text.trim())
  if(userRestriction||/(?:预算|budget).{0,12}(?:改|调整|change|update|\d)|(?:改|调整|change|update).{0,12}(?:预算|budget|时间|time)/i.test(text))return false
  const result=await api('/api/chat/merchant-reply',{method:'POST',body:JSON.stringify({text:recall?lastStaff.value:text,state:state.value,place:candidate.name})})
  if(!result.recognized)return await modelAnswer(text,lastStaff.value,null)
  if(!recall)lastStaff.value=text
  staffDiscussed.value=true
  if(result.price!=null)candidate.cost=result.price
  await modelAnswer(text,lastStaff.value,result);save();return true
 }
 const driver=ref(null),driverEl=ref(null)
 function amapTaxiUrl(m){const d=m.routeDest,o=m.routeOrig;if(!d?.location)return '';const end=(x)=>x.location+','+x.name.replace(/,/g,' ');const q=new URLSearchParams({to:end(d),mode:'car',src:'tripstep',callnative:'1'});if(o?.location)q.set('from',end(o));return 'https://uri.amap.com/navigation?'+q}
 function alertTag(a){return ({missed_last_train:t('Last train gone','末班车已过'),not_running_yet:t('Not running yet','尚未运营'),last_train_soon:t('Last train soon','末班车将至'),long_walk:t('Long walk','步行较远')})[a.kind]||t('Check this route','请留意')}
 function openDriver(m){const d=m.routeDest||{name:m.routeTo,name_en:m.routeToEn};if(!d.name)return;driver.value={kind:'taxi',name:d.name,address:typeof d.address==='string'?d.address:'',nameEn:d.name_en||'',addressEn:d.address_en||'',cost:m.taxiCost,amap:m.homeOffline?null:amapTaxiUrl(m),rotated:false,copied:false,noVoice:false};nextTick(()=>{const el=driverEl.value;el?.focus();Promise.resolve(el?.requestFullscreen?.()).then(()=>screen.orientation?.lock?.('landscape')).catch(()=>{}).finally(()=>setTimeout(fitDriver,250))})}
 function fitDriver(){if(!driver.value||driver.value.kind!=='taxi')return;driver.value.rotated=innerHeight>innerWidth&&Math.min(innerWidth,innerHeight)<700}
 function closeDriver(){if(document.fullscreenElement)document.exitFullscreen?.().catch(()=>{});try{screen.orientation?.unlock?.()}catch{}stopAloud();driver.value=null}
 function taxiSpeech(name,address){return '师傅您好，请送我到'+name+(address?'，地址是'+address:'')+'。谢谢！'}
 function driverSpeech(){const d=driver.value;if(d.zh)return d.zh;return taxiSpeech(d.name,d.address)}
 async function copyDriver(){const d=driver.value;try{await navigator.clipboard.writeText(d.zh||d.name+(d.address?' '+d.address:''));d.copied=true;setTimeout(()=>{if(driver.value)driver.value.copied=false},2000)}catch{}}
 window.addEventListener('resize',fitDriver)
 watch(()=>driver.value&&driverSpeech(),text=>{if(text)prepareAloud(text,'zh-CN')})  // audio ready before "Read aloud" is tapped
 function readDriver(){const d=driver.value;d.noVoice=false;readAloud(driverSpeech(),'zh-CN',()=>{if(driver.value===d)d.noVoice=true})}
 const ALLERGY_CHOICES=[['peanut','Peanuts','花生'],['tree_nut','Tree nuts','坚果'],['shellfish','Shellfish','虾蟹贝类'],['egg','Egg','鸡蛋'],['milk','Dairy','乳制品'],['soy','Soy','大豆'],['gluten','Wheat / gluten','小麦／麸质'],['sesame','Sesame','芝麻']]
 const DIET_CHOICES=[['vegetarian','Vegetarian','素食'],['vegan','Vegan','纯素'],['halal_confirmation','Halal','清真']]
 const AVOID_CHOICES=[['no_pork','Pork','猪肉'],['no_beef','Beef','牛肉'],['no_lamb','Lamb','羊肉'],['no_chicken','Chicken','鸡肉'],['no_duck','Duck','鸭肉'],['no_fish','Fish','鱼'],['no_shellfish','Shellfish','虾蟹贝类'],['no_offal','Offal','内脏']]
 const SPICE_CHOICES=[[0,'Not spicy','不辣'],[1,'Mild','微辣'],[2,'Medium','中辣'],[3,'Any','都可以']]
 function menuDiet(){return {allergies:state.value.allergies||[],dietary:(state.value.dietary||[]).filter(d=>[...DIET_CHOICES,...AVOID_CHOICES].some(([c])=>c===d)),spice:state.value.spice??null}}
 function setSpice(m,level){state.value.spice=state.value.spice===level?null:level;checkMenu(m)}
 function hasDiet(kind,code){return (state.value[kind]||[]).includes(code)}
 async function checkMenu(m){m.menuBusy=true;m.menuError='';try{const d=await api('/api/menu/check',{method:'POST',body:JSON.stringify({items:m.menu.map(i=>({zh:i.zh,price:i.price||null})),...menuDiet()})});const qty=Object.fromEntries(m.menu.map(i=>[i.zh,i.qty||0]));m.menu=d.items.map(i=>({...i,qty:qty[i.zh]||0}));m.menuChecked=true}catch(e){m.menuError=e.message}finally{m.menuBusy=false;save()}}
 function toggleDiet(m,kind,code){const s=state.value,list=[...(s[kind]||[])],i=list.indexOf(code);if(i>=0)list.splice(i,1);else list.push(code);s[kind]=list;if(kind==='allergies')s.allergy_known=true;else s.diet_known=true;checkMenu(m)}
 function dishQty(item,d){item.qty=Math.max(0,Math.min(20,(item.qty||0)+d));save()}
 function menuPicked(m){return (m.menu||[]).filter(i=>i.qty>0)}
 function dishName(i){return props.lang==='zh'?i.zh:(i.en||i.zh)}
 function dishPrice(i){return props.lang==='zh'?i.price:(i.price_en||i.price)}
 function spicyLabel(n){return n>=3?t('Very spicy','很辣'):n===2?t('Spicy','辣'):n===1?t('Mild','微辣'):''}
 function dishWorst(i){return i.flags?.some(f=>f.severity==='stop')?'stop':i.flags?.length?'ask':''}
 async function makeOrder(m){const items=menuPicked(m);if(!items.length)return;m.orderBusy=true;try{const c=await api('/api/menu/order',{method:'POST',body:JSON.stringify({items:items.map(i=>({zh:i.zh,en:i.en||null,qty:i.qty,flags:i.flags||[],spicy:i.spicy||0})),...menuDiet()})});reply('Here is your order card. Show it to the staff: it asks them to check the ingredients.','这是你的点餐卡，请给店员看，卡片会请他们核实食材。',{card:{zh:c.zh,en:c.en},orderCard:true})}catch(e){reply('Could not make the order card: '+e.message,'无法生成点餐卡：'+e.message)}finally{m.orderBusy=false}}
 function isDishLine(x){return / × [0-9]+$/.test(x)}
 function showCard(card){driver.value={kind:'order',zh:card.zh,lines:card.zh.split('\n'),rotated:false,copied:false,noVoice:false};nextTick(()=>{const el=driverEl.value;el?.focus();Promise.resolve(el?.requestFullscreen?.()).catch(()=>{})})}
 const home=ref(null),awaitingHome=ref(false)
 const homeKey=()=>`tripstep-home-v1-${props.user?.id||'guest'}`
 function loadHome(){try{home.value=JSON.parse(localStorage.getItem(homeKey())||'null')}catch{home.value=null}}
 function keepHome(place){const h={name:place.name,name_en:place.name_en||'',address:typeof place.address==='string'?place.address:'',address_en:place.address_en||'',location:place.location,city:place.city||'',city_en:place.city_en||''};home.value=h;try{localStorage.setItem(homeKey(),JSON.stringify(h))}catch{};prepareOffline()}
 loadHome()
 watch(()=>props.user?.id,loadHome)
 const online=ref(navigator.onLine)
 addEventListener('online',()=>{online.value=true;prepareOffline()});addEventListener('offline',()=>{online.value=false})
 function sosPhrases(){return phrases(home.value,ALLERGY_CHOICES.filter(([c])=>(state.value.allergies||[]).includes(c)))}
 function emergency(){add('user',t('Emergency','紧急求助'));reply('Call for help, or tap a phrase to show it full screen. All of this works without internet.','需要时直接拨打，或点一句话全屏给别人看。这些在没有网络时也能用。',{emergency:true});prepareOffline()}
 function openPhrase(p){driver.value={kind:'phrase',zh:p.zh,en:p.en,rotated:false,copied:false,noVoice:false};nextTick(()=>driverEl.value?.focus())}
 // While online, have the server make the audio for the emergency phrases and the hotel card; the offline cache keeps it.
 let prepared=''
 function prepareOffline(){if(!navigator.onLine)return;const texts=[...sosPhrases().map(p=>p.zh),...(home.value?[taxiSpeech(home.value.name,home.value.address)]:[])],key=texts.join('|');if(key===prepared)return;prepared=key;texts.forEach((x,i)=>setTimeout(()=>prepareAloud(x,'zh-CN'),i*400))}
 function locate(){return new Promise((resolve,reject)=>{if(!navigator.geolocation)return reject(Error('no geolocation'));navigator.geolocation.getCurrentPosition(async pos=>{try{resolve(await api('/api/chat/here?'+new URLSearchParams({lat:pos.coords.latitude,lon:pos.coords.longitude})))}catch(e){reject(e)}},reject,{enableHighAccuracy:true,timeout:12000,maximumAge:60000})})}
 async function takeMeHome(change=false){
  if(!home.value||change){awaitingHome.value=true;reply('Which hotel are you staying at? Type its name and I will find it on the map. I only keep it on this phone.','你住在哪家酒店？输入酒店名称，我在地图上查找。只保存在这台手机上。');return}
  const h=home.value;let here=null,why=''
  const offline=()=>{reply('You are offline, so I cannot look up routes or order a taxi. Show the driver your hotel:','现在没有网络，没法查路线或叫车。把酒店给司机看：',{homeCard:true,homeOffline:true,routeDest:{...h}});save()}
  if(!navigator.onLine)return offline()
  busy.value=true
  try{here=await locate()}catch(e){if(e?.offline){busy.value=false;return offline()}why=e?.code===1?t('Location permission was denied.','没有获得定位权限。'):(e?.message||'')}
  busy.value=false
  const far=here?kmBetween(here.location,h.location):0
  if(far>80){const city=here.city_en||here.city||t('here','这里'),hcity=t(h.city_en||h.city||'',h.city||'')
   reply('Your saved hotel, '+(h.name_en||h.name)+(hcity?' in '+hcity:'')+', is about '+Math.round(far).toLocaleString('en')+' km from you ('+city+'). That is a train or flight, not a taxi or metro ride. Staying somewhere else tonight? Change your hotel.',
    '你保存的酒店'+h.name+(h.city?'（'+h.city+'）':'')+'离你（'+(here.city||'这里')+'）约 '+Math.round(far)+' 公里，需要乘火车或飞机，不能打车或坐地铁过去。今晚住在别处？请更换酒店。',
    {homeCard:true,homeFar:Math.round(far),routeDest:{...h}});save();return}
  reply(here?'Going back to '+(h.name_en||h.name)+'. Order a taxi or show the driver your hotel, or take the routes below.':'Going back to '+(h.name_en||h.name)+'. I could not get your location ('+why+'), so there are no routes, but the taxi options still work.',
   here?'回'+h.name+'。可以打车、把酒店给司机看，或者看下面的路线。':'回'+h.name+'。没能获取你的位置（'+why+'），所以没有路线，但打车功能照样能用。',
   {homeCard:true,routeTo:h.name,routeToEn:h.name_en,routeDest:{...h},routeOrig:here?{name:here.name,location:here.location}:null,taxiCost:null})
  if(here){origin.value=here;destination.value=h;state.value.city=here.city||h.city||state.value.city;if(here.city_en)state.value.city_en=here.city_en;await route('transit')}
  save()}
 function kmBetween(a,b){const [x1,y1]=a.split(',').map(Number),[x2,y2]=b.split(',').map(Number),r=Math.PI/180,h=Math.sin((y2-y1)*r/2)**2+Math.cos(y1*r)*Math.cos(y2*r)*Math.sin((x2-x1)*r/2)**2;return 12742*Math.asin(Math.sqrt(h))}
 async function searchHome(text){
  let city=state.value.city;if(!city){try{city=(await locate()).city}catch{}}
  reply('Looking for hotels matching “'+text+'”…','正在搜索酒店“'+text+'”……')
  try{const data=await api('/api/chat/hotel?'+new URLSearchParams({q:text,city:city||'',lang:props.lang}));const places=(data.places||[]).filter(p=>p.location).slice(0,5);if(!places.length){reply('I could not find that hotel. Try its name with the city, like “Hilton Shanghai”, or copy it from your booking.','没有找到这家酒店。请加上城市再试，例如“上海希尔顿”，或复制预订信息上的酒店名称。');return}awaitingHome.value=false;reply('Which one is your hotel?','哪一个是你的酒店？',{places,placeKind:'home'})}catch(e){reply('Map search is unavailable: '+e.message,'地图搜索暂时不可用：'+e.message)}}
 // Screen guide: screenshot → English labels + next tap. Images stay in memory only (too big for the saved chat).
 const shots=new Map(),screenInput=ref(null),screenView=ref(null),screenZoom=ref(1),screenGoal=ref(''),screenDone=ref([]),screenAwait=ref('')
 function pickScreen(){screenInput.value?.click()}
 function shotImage(m){return m?.shot?shots.get(m.shot.id)||null:null}
 function shrinkShot(file){return new Promise((resolve,reject)=>{const reader=new FileReader();reader.onerror=reject;reader.onload=()=>{const url=reader.result;if(file.size<1500000)return resolve(url);const img=new Image();img.onload=()=>{const s=Math.min(1,1290/img.width),c=document.createElement('canvas');c.width=Math.round(img.width*s);c.height=Math.round(img.height*s);c.getContext('2d').drawImage(img,0,0,c.width,c.height);resolve(c.toDataURL('image/jpeg',0.9))};img.onerror=()=>resolve(url);img.src=url};reader.readAsDataURL(file)})}
 async function uploadScreen(e){const file=e.target.files?.[0];e.target.value='';if(!file)return;if(file.size>6000000||!['image/jpeg','image/png','image/webp'].includes(file.type)){reply('Choose a PNG, JPEG or WebP screenshot under 6 MB.','请选择 6 MB 以内的 PNG、JPEG 或 WebP 截图。');return}
  const prev=[...messages.value].reverse().find(m=>m.shot);if(screenGoal.value&&prev?.shot.step&&prev.shot.goal===screenGoal.value)screenDone.value=[...screenDone.value,prev.shot.step.en].slice(-10)
  add('user',screenGoal.value?t('Next screen for: '+screenGoal.value,'下一屏，目标：'+screenGoal.value):t('Screenshot: ','截图：')+file.name);screenAwait.value=''
  imageBusy.value=true;try{await readScreen(await shrinkShot(file),screenGoal.value)}catch(err){reply('I could not read that screen: '+err.message,'无法识别这张截图：'+err.message)}finally{imageBusy.value=false;save()}}
 async function readScreen(image,goal){
  const data=await api('/api/screen',{method:'POST',body:JSON.stringify({image,goal,done:goal?screenDone.value:[],lang:props.lang})})
  const id=crypto.randomUUID();shots.set(id,image)
  const about=data.screen?t(data.screen.en,data.screen.zh):data.error||t('Here is the text I found on this screen.','这是截图上识别到的文字。')
  if(!data.boxes.length&&!data.screen){reply('I could not find any text on that image. Send a screenshot of the app screen.','这张图片上没有识别到文字，请发送 App 界面的截图。');return}
  add('assistant',about,{shot:{id,goal,width:data.width,height:data.height,boxes:data.boxes,goals:goal?[]:data.goals,step:data.step,warn:data.warn,error:data.screen?data.error:null,original:false}})
  if(!goal)screenAwait.value=messages.value[messages.value.length-1].id}
 async function askScreen(m,goal){goal=(goal||'').trim();if(!goal||busy.value)return;const image=shotImage(m);screenAwait.value='';screenGoal.value=goal;screenDone.value=[];add('user',goal)
  if(!image){reply('Send the screenshot again and I will look at it with this goal.','请重新发送截图，我会按这个目标来看。');return}
  busy.value=true;try{await readScreen(image,goal)}catch(err){reply('The screen guide is unavailable: '+err.message,'截图指引暂时不可用：'+err.message)}finally{busy.value=false;save();scroll()}}
 function stopScreen(){screenGoal.value='';screenDone.value=[];screenAwait.value='';reply('Done. Send another screenshot any time.','好的。需要时随时再发截图。')}
 function openShot(m){if(!shotImage(m))return;screenZoom.value=1;screenView.value=m;nextTick(()=>{document.querySelector('.shot-overlay')?.focus();document.querySelector('.shot-overlay .shot-target')?.scrollIntoView({block:'center'})})}
 function lineName(l){return props.lang==='zh'?l.line_zh:l.line_en}
 function placeName(p){return t(p.name_en||p.name,p.name)}
 function placeAddress(p){const zh=typeof p.address==='string'?p.address:'';return t(p.address_en||'',zh)}
 function stop(l,k){return t(l[k+'_en']||l[k+'_py']||l[k+'_zh'],l[k+'_zh'])}
 function tagLabel(k){return {fastest:t('Fastest','最快'),least_walking:t('Least walking','步行最少')}[k]||k}
 function textOn(hex){const n=parseInt(hex.slice(1),16);return ((n>>16)*299+(n>>8&255)*587+(n&255)*114)/1000>150?'#1d2b3a':'#fff'}
 function lineStyle(l,rail){const c=l.color||(l.kind==='bus'?'#5f7f9f':'#2674d4');return rail?{'--line':c}:{background:c,color:textOn(c)}}
 function dist(m){return m>=1000?(m/1000).toFixed(1)+t(' km',' 公里'):Math.round(m)+t(' m',' 米')}
 function walkTarget(legs,j){const n=legs[j+1];if(!n)return t('to your destination','到达终点');const at=stop(n,'from');if(n.entrance)return t('to '+(n.entrance.en||n.entrance.zh)+' of '+at+' station','到'+n.from_zh+'站 '+n.entrance.zh);if(legs.slice(0,j).some(l=>l.kind!=='walk'))return t('to '+lineName(n)+' at '+at,'到'+n.from_zh+'换乘'+n.line_zh);return t('to '+at,'到'+n.from_zh)}
 function firstMetro(legs){return legs.findIndex(l=>l.kind==='metro')}
 function boardLabel(legs,j){return legs.slice(0,j).some(l=>l.kind!=='walk')?t('Change here','在此换乘'):t('Board','上车')}
 function routeOpen(m,i){return (m.openRoute??-1)===i}
 function toggleRoute(m,i){m.openRoute=routeOpen(m,i)?-1:i;save()}
 function blocked(r){return !!r.alerts?.some(a=>a.severity==='stop')}
 function openNotices(r,e){if(!e.target.open||props.lang==='zh')return;for(const n of r.notices||[]){if(typeof n!=='object'||n.en||n.loading||n.tried)continue;n.loading=true;api('/api/chat/notice',{method:'POST',body:JSON.stringify({text:n.zh})}).then(d=>{n.en=d.en||null}).catch(()=>{}).finally(()=>{n.loading=false;n.tried=true;save()})}}
 function tagRoutes(routes){if(routes.length<2)return;const best=(key,label)=>{const v=routes.map(r=>blocked(r)?Infinity:(r[key]??Infinity)),min=Math.min(...v);if(min===Infinity||v.every(x=>x===min))return;routes[v.indexOf(min)].tags.push(label)};routes.forEach(r=>r.tags=[]);best('duration_min','fastest');best('walk_m','least_walking')}
 async function route(mode){
  if(!origin.value||!destination.value)return;busy.value=true
  try{const data=await api('/api/chat/routes',{method:'POST',body:JSON.stringify({origin:origin.value.location,destination:destination.value.location,city:state.value.city,mode,language:props.lang})});if(!data.routes?.length){reply('No routes were returned. Try another mode or confirm the locations.','没有查到路线，请尝试其他方式或检查起终点。');return}const checked=data.routes.map(r=>({...r,violations:[...(state.value.time_limit!=null&&r.duration_min!=null&&r.duration_min>state.value.time_limit?[t('Exceeds your time limit','超过你的时间限制')]:[]),...(state.value.budget!=null&&r.cost_cny!=null&&r.cost_cny>state.value.budget?[t('Exceeds your budget','超过你的预算')]:[])],unknown:[...(state.value.time_limit!=null&&r.duration_min==null?[t('Time unknown','耗时未知')]:[]),...(state.value.budget!=null&&r.cost_cny==null?[t('Fare unknown','票价未知')]:[]),...(state.value.step_free?[t('Step-free access not verified','无障碍尚未核实')]:[])]}));if(mode==='transit')tagRoutes(checked);reply('Here are the best routes. Tap one to see every step.','以下是推荐路线，点开查看每一步。',{routes:checked,gate:data.gate||null,routeMode:mode,routeFrom:origin.value.name,routeTo:destination.value.name,routeFromEn:origin.value.name_en,routeToEn:destination.value.name_en,routeOrig:{name:origin.value.name,location:origin.value.location||''},routeDest:{name:destination.value.name,location:destination.value.location||'',address:typeof destination.value.address==='string'?destination.value.address:'',name_en:destination.value.name_en||'',address_en:destination.value.address_en||''},openRoute:-1,taxiCost:data.taxi_cost_cny??null})}catch(e){reply('Route lookup failed: '+e.message,'路线查询失败：'+e.message)}finally{busy.value=false;save()}
 }
 function candidateQuestion(){const s=state.value;if(!candidate.name){candidateField.value='name';reply('What is the restaurant, dish, venue or service name?','商家、菜品、场馆或服务的名称是什么？');return}if(candidate.cost===null){candidateField.value='cost';reply('What is the confirmed price per person in CNY?','每人的实际价格是多少元？');return}if(candidate.minutes===null){candidateField.value='minutes';reply('How many minutes will it take, according to the provider?','商家或服务方说需要多少分钟？');return}if(!candidate.payments.length){candidateField.value='payments';reply('Which of your payment methods does this provider actually accept?','这家商户实际接受你哪几种支付方式？');return}candidateField.value='';return submitCandidate()}
 function readNumber(text){const match=text.match(/\d+(?:\.\d+)?/);return match?Number(match[0]):null}
 function recordCandidateFacts(text){
  const low=text.toLowerCase();const amount=low.match(/(?:价格|价钱|售价|费用|price|cost)\s*(?:是|为|:|：|\s)*[¥￥]?\s*(\d+(?:\.\d+)?)|[¥￥]\s*(\d+(?:\.\d+)?)|(\d+(?:\.\d+)?)\s*(?:元|块|cny\b|yuan\b)/i)
  const minutes=low.match(/(\d+)\s*(?:分钟|分(?:钟)?内|minutes?\b|mins?\b)/i)
  if(amount){const n=Number(amount[1]||amount[2]||amount[3]);if(n>0&&n<=100000)candidate.cost=n}
  if(minutes){const n=Number(minutes[1]);if(n>0&&n<=1440)candidate.minutes=n}
  const map={alipay:['支付宝','alipay'],wechat:['微信','wechat'],card:['银行卡','信用卡','card'],cash:['现金','cash']}
  const methods=Object.entries(map).filter(([id,words])=>words.some(w=>low.includes(w))&&!words.some(w=>new RegExp('(?:不支持|没有|不收|no |not accept(?:ed)? )\\s*'+w,'i').test(low))).map(([id])=>id)
  if(methods.length)candidate.payments=Array.from(new Set([...candidate.payments,...methods]))
 }
 async function candidateReply(text){
  const low=text.toLowerCase().trim(),num=readNumber(low)
  if(candidateField.value==='name'){
   const named=text.match(/^(?:商家(?:是|叫)?|店名(?:是|叫)?|菜名(?:是|叫)?|我选|我要|选择)?\s*(.+?)(?=\s*[，,;；]\s*(?:价格|价钱|售价|费用|\d|支付宝|微信|现金)|\s+(?:price|cost)\b|\s*\d+(?:\.\d+)?\s*(?:元|块))/i)
   candidate.name=(named?.[1]||text).trim().replace(/[，,;；:：]+$/,'').slice(0,150)
   recordCandidateFacts(text)
  }
  else if(candidateField.value==='cost'){if(!num||num>100000){reply('Please provide a positive CNY price.','请提供大于零的人民币价格。');return}candidate.cost=num}
  else if(candidateField.value==='minutes'){if(!num||!Number.isInteger(num)||num>1440){reply('Please provide a whole number of minutes.','请输入有效的分钟数。');return}candidate.minutes=num}
  else if(candidateField.value==='payments'){
   const map={alipay:['支付宝','alipay'],wechat:['微信','wechat'],card:['银行卡','信用卡','card'],cash:['现金','cash']};candidate.payments=Object.entries(map).filter(([id,words])=>words.some(w=>low.includes(w))&&!['没有'+words[0],'不支持'+words[0],'no '+id].some(w=>low.includes(w))).map(([id])=>id)
   if(!candidate.payments.length){reply('Which payment methods does the provider accept?','商家接受哪些支付方式？');return}
  }
  if(candidateField.value==='cost'||candidateField.value==='minutes')recordCandidateFacts(text)
  save();await candidateQuestion()
 }
 async function taskEvent(action,extra={}){if(!task.value)return;try{const data=await api('/api/live/tasks/'+task.value.id+'/events',{method:'POST',body:JSON.stringify({action,version:task.value.version,...extra})});task.value=data;save();return data}catch(e){reply('Could not update the task: '+e.message,'任务更新失败：'+e.message);return null}}
 async function submitCandidate(){
  const result=await taskEvent('candidate',{candidate:{...candidate}});if(!result)return
  if(!result.assessment.eligible){reply('This option does not meet your constraints: '+result.assessment.reasons.join('; '),'这个方案不符合你的条件：'+result.assessment.reasons.join('；')+'。请给我另一个方案。');Object.assign(candidate,{name:'',cost:null,minutes:null,payments:[],known_allergens:[],step_free:null,note:''});candidateField.value='name';save();return}
  reply('The entered price, time and payment pass the filter. These details are user-supplied, not independently verified.','填写的价格、时间和支付方式通过了筛选。信息由你提供，尚未得到平台独立验证。',{card:result.card})
  if(state.value.scenario==='food')reply('Please show the card to staff and check ingredients, cross-contact, price and payment. Tell me what staff actually confirmed.','请向工作人员核实配料、交叉接触、价格与支付方式，并告诉我对方的实际回复。');else reply('Please check the price, timing, payment and any ID requirements with the provider. Tell me what they actually confirmed.','请向服务方核实价格、时间、支付方式和证件要求，并告诉我对方的实际回复。')
 }
 async function onTaskText(text){
  const current=task.value?.state,low=text.toLowerCase()
  if(/(?:更改|修改|改成|改为|调整|更正|change|update|correct).{0,18}(?:预算|时间|人数|过敏|饮食|支付|budget|time|allerg|diet|payment)|(?:预算|时间|人数|过敏|饮食|支付|budget|time|allerg|diet|payment).{0,12}(?:改成|改为|调整|更改|change|update|correct)/i.test(text)){
   if(['AWAITING_USER_ACTION','AWAITING_RECONCILIATION'].includes(current)){reply('Please resolve the pending action and payment status before changing the plan.','请先处理当前操作并核对扣款状态，再修改方案。');return}
   task.value=null;Object.assign(candidate,{name:'',cost:null,minutes:null,payments:[],known_allergens:[],step_free:null,note:''});candidateField.value='';reply('I will keep the other conditions and apply your correction to a new plan.','我会保留其他条件，用你的更正重新规划。');await process(text);return
  }
  if(current==='NEEDS_CANDIDATE'||current==='BLOCKED')return candidateReply(text)
  if(current==='NEEDS_VERIFICATION'){
   if(/不确定|不清楚|不保证|未确认|没有确认|没确认|无法确认|不能确认|可能|也许|unsure|uncertain|unknown|not sure|cannot confirm|can.t confirm|maybe|not confirmed/i.test(text)||!/(商家|店员|工作人员|店家|staff|merchant|restaurant).{0,12}(确认|说|答复|回复|confirmed|said|verified)|(?:staff|merchant).*(confirmed|said|verified)/i.test(text)){reply('Please record what the staff actually confirmed. If they are unsure, do not treat the option as safe.','请记录工作人员实际确认的内容。如果对方不确定，请不要把方案当作安全。');return}
   const gaps=[];if(!/(?:价格|总价|价钱|收费|票价|\d+\s*(?:元|块|cny|yuan)|price|cost|fare)/i.test(text))gaps.push(t('price','价格'));if(!/(?:时间|耗时|多久|\d+\s*(?:分钟|分|小时|minutes?|mins?)|duration|time)/i.test(text))gaps.push(t('time','时间'));if(!/(?:支付|付款|支付宝|微信|现金|银行卡|payment|alipay|wechat|cash|card)/i.test(text))gaps.push(t('payment','支付方式'))
   if(task.value.profile.allergies.length&&task.value.intent.scenario==='food'){if(!/(?:配料|食材|原料|成分|花生|大豆|鸡蛋|乳|虾|贝|芝麻|坚果|小麦|麸质|ingredient|allergen|peanut|shellfish|milk|egg|soy|gluten|sesame|nut)/i.test(text))gaps.push(t('ingredients','配料'));if(!/(?:交叉|共用|锅具|厨具|设备|cross.contact|shared|equipment)/i.test(text))gaps.push(t('cross-contact','交叉接触'))}
   if(task.value.intent.scenario==='ticket'&&!/(?:护照|证件|预约|passport|identification|reservation)/i.test(text))gaps.push(t('ID and reservation','证件与预约'))
   if(task.value.profile.step_free&&!/(?:无障碍|电梯|轮椅|step.free|accessible|wheelchair|lift)/i.test(text))gaps.push(t('step-free access','无障碍通行'))
   if(gaps.length){reply('Please ask staff about these items too: '+gaps.join(', ')+'. Record their complete reply before continuing.','还需要向工作人员确认：'+gaps.join('、')+'。请记录完整回复后再继续。');return}
   if(await taskEvent('verified',{evidence:text}))reply('I saved your account of the reply. If you want to proceed with the provider, reply “confirm”.','已记录你转述的回复。如果你决定在实际商家或官方渠道继续，请回复“确认”。')
  }else if(current==='READY'){
   if(!/^(确认|继续|好的确认|confirm|yes\b)/i.test(text.trim())){reply('Please reply “confirm” when you decide to proceed, or ask staff to clarify further.','决定继续时请回复“确认”，也可以先向工作人员进一步核实。');return}
   if(await taskEvent('confirm',{evidence:text}))reply('Please complete the action yourself with the provider. Afterwards, tell me what happened. TripStep has not placed an order or charged you.','请在实际商家或官方渠道自行操作，然后告诉我结果。TripStep 没有代为下单或扣款。')
  }else if(current==='AWAITING_USER_ACTION'){
   if(/支付失败|付款失败|付不了|扣款失败|payment (?:failed|declined)|card (?:failed|declined)/i.test(low)){
    const methods=task.value.assessment.available_payments,mentioned=methods.filter(p=>({alipay:/支付宝|alipay/i, card:/银行卡|信用卡|card/i,wechat:/微信|wechat/i,cash:/现金|cash/i}[p]).test(text));if(mentioned.length!==1){reply('Which payment method failed? Please name it.','是哪种支付方式失败了？请告诉我具体方式。');return}
    if(await taskEvent('payment_failed',{payment:mentioned[0],evidence:text}))reply('Please check your payment record and ask the provider. Do not retry while the debit status is unknown. Tell me only after you have confirmed “no debit” or “refunded”.','请核对支付账单并询问商家。扣款状态不明时先不要再次付款；确认后告诉我“已确认未扣款”或“已确认退款”。')
   }else if(/已完成|已经完成|我完成了|已经买到|已经买了|已经付款|completed|finished|success/i.test(low)){
    if(await taskEvent('result',{outcome:'success',evidence:text}))reply('I recorded your reported result. It is not a provider-verified receipt.','已记录你的完成反馈；这不是服务商验证的回执。')
   }else reply('Tell me the actual result, or say which payment method failed.','请告诉我实际结果，或者说明哪种支付方式失败。')
  }else if(current==='AWAITING_RECONCILIATION'){
   const noDebit=/(?:已确认|确认|checked|confirmed).{0,10}(?:未扣款|没有扣款|没有扣钱|no debit|not charged)/i.test(low),refunded=/(?:已确认|确认|checked|confirmed).{0,10}(?:退款|已退|refunded)/i.test(low)
   if(!noDebit&&!refunded){reply('The debit is still unresolved. Check your account and the provider before trying another payment.','目前仍未确认扣款状态。请先查账并联系商家，再尝试其他支付方式。');return}
   const result=await taskEvent('reconcile',{charge_status:noDebit?'not_charged':'refunded',evidence:text});if(result?.state==='NEEDS_VERIFICATION'){reply('I checked the remaining payment methods against your original constraints. Please re-confirm the revised option with staff.','我已按原有条件检查剩余支付方式，请与商家重新核实调整后的方案。',{card:result.card})}else if(result){candidate.name='';candidateField.value='name';reply('No current payment option meets the constraints. Please provide another actual option or change your conditions explicitly.','当前没有满足条件的支付方式，请提供其他实际方案，或明确修改你的条件。')}
  }else if(current==='USER_REPORTED_COMPLETE')reply('This task is closed. Start a new conversation for another request.','这个任务已结束。可以开启新对话处理其他需求。')
 }
 async function send(value){const text=(value??input.value).trim();if(!text||busy.value)return;input.value='';if(screenAwait.value){const m=messages.value.find(x=>x.id===screenAwait.value);if(m){input.value='';await askScreen(m,text);return}screenAwait.value=''}add('user',text);if(awaitingHome.value){await searchHome(text);save();return}if(HOME_WORDS.test(text)){await takeMeHome();return}busy.value=true;error.value='';try{const analysis=await api('/api/chat/turn',{method:'POST',body:JSON.stringify({text,state:state.value,language:props.lang})});if(analysis.switched)await process(text,analysis);else if(await interpretStaff(text)){}else if(task.value)await onTaskText(text);else await process(text,analysis)}catch(e){reply('Something went wrong: '+e.message,'处理时遇到问题：'+e.message)}finally{busy.value=false;save();scroll()}}
 function reset(){screenGoal.value='';screenDone.value=[];screenAwait.value='';screenView.value=null;messages.value=[];state.value={};task.value=null;Object.assign(candidate,{name:'',cost:null,minutes:null,payments:[],known_allergens:[],step_free:null,note:''});candidateField.value='';origin.value=null;destination.value=null;pendingMap.value='';pendingLogin.value=false;staffDiscussed.value=false;lastStaff.value='';reply('Hi! Tell me what you need in China. Include any budget, time or dietary requirements you already know.','你好！告诉我你在中国想做什么。预算、时间或饮食要求也可以一起说。');save()}
 async function upload(e){const file=e.target.files?.[0];if(!file)return;if(file.size>6000000||!['image/jpeg','image/png','image/webp'].includes(file.type)){reply('Choose a JPEG, PNG or WebP under 6 MB.','请选择 6 MB 以内的 JPEG、PNG 或 WebP 菜单图片。');return}imageBusy.value=true;add('user',t('Uploaded menu image: ','上传了菜单图片：')+file.name);try{let image=await new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(reader.result);reader.onerror=reject;reader.readAsDataURL(file)});const data=await api('/api/menu/read',{method:'POST',body:JSON.stringify({image})});if(!data.items?.length)reply('I could not read any menu items. You can type an item name instead.','没有识别到菜单菜品，可以直接输入菜名。');else{reply('I read '+data.items.length+' dishes. Check them against your allergies and diet below, add the ones you want, then make an order card for the staff.','识别到 '+data.items.length+' 道菜。下面会按你的过敏和饮食要求标记，选好菜后生成给店员看的点餐卡。',{menu:data.items.map(i=>({...i,qty:0})),menuBusy:true});checkMenu(messages.value[messages.value.length-1])}}catch(e){reply('Menu recognition failed: '+e.message,'菜单识别失败：'+e.message)}finally{imageBusy.value=false;e.target.value='';save()}}
 async function chooseMenu(item){add('user',item.zh);candidate.name=item.zh;candidateField.value='cost';if(!task.value){reply('I noted this dish. First, tell me the rest of your request and constraints.','记下这道菜了。请先告诉我你的需求和相关限制。');return}reply('Please tell me the confirmed price per person in CNY.','请告诉我向商家确认后的每人价格（人民币）。');save()}
 let listener=null
 async function voice(){if(listener){listener.stop();return}if(transcribing.value)return;const problem=listenProblem();if(problem){reply(...problem);return}
  try{listener=await listen({onTranscribing:()=>{recording.value=false;transcribing.value=true}})}catch(e){if(e?.name==='NotAllowedError')reply('Microphone access is blocked. Allow it for this site in the browser settings, or type instead.','麦克风权限被拒绝。请在浏览器设置中允许本网站使用麦克风，或直接打字。');else reply('Could not start the microphone. Please type instead.','无法打开麦克风，请直接打字。');return}
  recording.value=true
  try{const text=await listener.result;if(text){input.value=(input.value.trim()?input.value.trim()+' ':'')+text;reply('Please check the transcript, then send it.','请检查语音转写，确认后发送。')}else reply('I did not catch anything. Hold the phone a little closer and try again.','没有听清，请把手机拿近一点再说一次。')}catch(e){reply('Voice recognition failed: '+e.message,'语音识别失败：'+e.message)}finally{listener=null;recording.value=false;transcribing.value=false}}
 function speak(text,lang){readAloud(text,lang,()=>reply('This device cannot read this aloud. Show the screen instead.','此设备无法朗读，请直接出示屏幕。'))}
 async function copy(card){try{await navigator.clipboard.writeText(card.zh+'\n\n'+card.en);reply('Card copied.','沟通卡已复制。')}catch{reply('Please select the text and copy it.','请手动选择并复制文字。')}}
 watch(()=>props.user?.id,async(newId)=>{if(newId===lastUser)return;if(!newId){lastUser='guest';messages.value=[];state.value={};task.value=null;reset();return}lastUser=newId;if(pendingLogin.value){pendingLogin.value=false;busy.value=true;try{await createTask()}catch(e){reply('Could not save the task: '+e.message,'保存任务失败：'+e.message)}finally{busy.value=false;save()}}else if(!messages.value.length)restore()})
 onMounted(async()=>{setTimeout(prepareOffline,4000);const restored=restore();if(props.initialText?.trim()){reset();await send(props.initialText)}else if(!restored)reset();if(props.initialFile)await upload({target:{files:[props.initialFile],value:''}});scroll()})
 return {findNear,pickChoice,folder,mic,home,homeIcon,takeMeHome,phoneIcon,screenInput,screenView,screenZoom,screenGoal,pickScreen,shotImage,uploadScreen,askScreen,stopScreen,openShot,ALLERGY_CHOICES,DIET_CHOICES,AVOID_CHOICES,SPICE_CHOICES,setSpice,hasDiet,toggleDiet,dishQty,menuPicked,dishName,dishPrice,spicyLabel,dishWorst,makeOrder,showCard,isDishLine,alertTag,amapTaxiUrl,speakerIcon,readDriver,driver,driverEl,openDriver,closeDriver,driverSpeech,copyDriver,placeName,placeAddress,stop,tagLabel,taxiIcon,openNotices,walkIcon,cardIcon,sosIcon,online,emergency,openPhrase,sosPhrases,NUMBERS,NUMBERS_NOTE,firstMetro,trainIcon,busIcon,lineName,lineStyle,dist,walkTarget,boardLabel,routeOpen,toggleRoute,input,messages,state,task,busy,error,showDetails,recording,transcribing,imageBusy,candidate,candidateField,scrollbox,fileInput,t,summary,send,reset,upload,chooseMenu,voice,speak,copy,mapSearch,choosePlace,route,emit}
},template:`<div class="chat-screen"><div v-if="screenView&&shotImage(screenView)" class="shot-overlay" role="dialog" aria-modal="true" :aria-label="t('Screenshot with English labels','带英文标注的截图')" tabindex="-1" @keydown.esc="screenView=null"><div class="shot-overlay-bar"><p>{{screenView.shot.step?t(screenView.shot.step.en,screenView.shot.step.zh):screenView.text}}</p><button type="button" :aria-pressed="screenZoom>1" @click="screenZoom=screenZoom>1?1:2">{{screenZoom>1?t('Fit','适应'):t('Zoom','放大')}}</button><button v-if="screenView.shot.boxes.some(b=>b.en)" type="button" @click="screenView.shot.original=!screenView.shot.original">{{screenView.shot.original?t('English','英文'):t('Original','原文')}}</button><button type="button" class="primary" @click="screenView=null">{{t('Close','关闭')}}</button></div><p v-if="screenView.shot.boxes.some(b=>b.en)&&!screenView.shot.original" class="shot-hint">{{t('Tap a label to see the original and the full English. Small print: tap the highlighted spot, or zoom in.','点标注可查看原文和完整翻译。小字：点高亮处或放大查看。')}}</p><div class="shot-overlay-body"><ShotFrame :shot="screenView.shot" :image="shotImage(screenView)" :original="screenView.shot.original" :zoom="screenZoom" :interactive="true"></ShotFrame></div></div><div v-if="driver" ref="driverEl" class="driver-overlay" :class="{rotated:driver.rotated}" role="dialog" aria-modal="true" :aria-label="driver.kind==='order'?t('Order card for staff','给店员看的点餐卡'):t('Card for the taxi driver','给司机看的卡片')" tabindex="-1" @keydown.esc="closeDriver"><div class="driver-card">
<template v-if="driver.kind==='phrase'"><h2 class="driver-name driver-phrase" lang="zh">{{driver.zh}}</h2><p v-if="lang!=='zh'" class="driver-en">{{driver.en}}</p></template>
<template v-else-if="driver.kind==='order'"><p class="driver-ask" lang="zh">{{driver.lines[0]}}</p><ul class="staff-lines" lang="zh"><li v-for="(l,i) in driver.lines.slice(1).filter(isDishLine)" :key="i">{{l}}</li></ul><p v-for="(l,i) in driver.lines.slice(1).filter(x=>!isDishLine(x))" :key="'n'+i" class="staff-note" lang="zh">{{l}}</p></template>
<template v-else><p class="driver-ask" lang="zh">师傅您好，请送我到：</p>
<h2 class="driver-name" lang="zh">{{driver.name}}</h2>
<p v-if="driver.address" class="driver-address" lang="zh">{{driver.address}}</p></template>
<p v-if="driver.kind==='taxi'&&lang!=='zh'&&driver.nameEn" class="driver-en">{{driver.nameEn}}<template v-if="driver.addressEn"> · {{driver.addressEn}}</template></p>
<div class="driver-actions"><a v-if="driver.amap" class="driver-amap" :href="driver.amap" target="_blank" rel="noopener">{{t('Order in Amap','在高德打车')}} ↗</a><button type="button" @click="readDriver"><span class="route-icon" v-html="speakerIcon"></span>{{t('Read it aloud','朗读')}}</button><button type="button" @click="copyDriver">{{driver.copied?t('Copied','已复制'):driver.kind!=='taxi'?t('Copy','复制'):t('Copy address','复制地址')}}</button><button v-if="driver.kind==='taxi'" type="button" @click="driver.rotated=!driver.rotated">{{t('Rotate','旋转')}}</button><button type="button" class="primary" @click="closeDriver">{{t('Close','关闭')}}</button></div>
<small v-if="driver.noVoice" class="driver-novoice">{{t('This device has no Chinese voice for reading aloud. Show the screen instead.','此设备没有中文朗读语音，请直接出示屏幕。')}}</small>
<small v-if="driver.kind==='order'">{{t('Show this screen to the staff','把屏幕给店员看')}}</small><small v-else-if="driver.kind==='phrase'">{{t('Show this screen to someone nearby, or tap Read it aloud','把屏幕给身边的人看，或点朗读')}}</small><small v-else-if="driver.cost>0">{{t('Taxi about ¥'+driver.cost+' (Amap estimate) · show this screen to the driver','打车约¥'+driver.cost+'（高德估价）· 把屏幕给司机看')}}</small><small v-else>{{t('Show this screen to the driver','把屏幕给司机看')}}</small>
</div></div><div class="chat-top"><div><span class="chat-avatar">✦</span><div><strong>TripStep</strong><small>{{t('Your travel companion','你的旅行搭子')}}</small></div></div><div class="chat-top-actions"><button @click="showDetails=!showDetails">{{t('Review / edit','查看／修改')}}</button><button @click="reset">＋ {{t('New chat','新对话')}}</button><button @click="emit('home')">{{t('Home','首页')}}</button></div></div>
 <div v-if="showDetails" class="chat-details"><strong>{{t('What I understand','我理解的条件')}}</strong><p v-if="!summary().length">{{t('No details yet.','还没有记录条件。')}}</p><ul><li v-for="line in summary()">{{line}}</li></ul><p>{{t('Tell me in the chat if anything needs correcting.','条件有误时，直接在对话中告诉我。')}}</p><button @click="emit('advanced',state)">{{t('Advanced workspace','查看完整工作台')}}</button></div>
 <div class="chat-messages" ref="scrollbox" aria-live="polite"><div v-for="m in messages" :key="m.id" class="chat-turn" :class="m.role"><div v-if="m.role==='assistant'" class="assistant-label"><span class="assistant-avatar">✦</span><strong>{{t('Your companion','随行助手')}}</strong></div><div class="chat-bubble"><p>{{m.text}}</p><p v-if="m.sourceUrl"><a :href="m.sourceUrl" target="_blank" rel="noopener noreferrer">{{t('Official source','官方来源')}}</a> · {{t('checked','核查日期')}} {{m.sourceChecked}}</p><small v-if="m.aiSource" class="chat-model-source">{{m.aiSource==='model'?t('AI-assisted · Check important details','大模型辅助 · 重要信息请核实'):m.aiSource==='rate_limited'?t('Model busy · Local rules used','模型繁忙 · 已使用本地规则'):t('Model unavailable · Local rules used','大模型不可用 · 已使用本地规则')}}</small><div v-if="m.summary?.length" class="chat-summary"><span>{{t('UNDERSTOOD SO FAR','已理解的条件')}}</span><ul><li v-for="line in m.summary">{{line}}</li></ul></div><div v-if="m.places?.length" class="chat-choices"><button v-for="(p,i) in m.places" :key="i" @click="choosePlace(m.placeKind,p)"><strong>{{placeName(p)}}</strong><small><template v-if="placeAddress(p)">{{placeAddress(p)}} · </template>{{t(p.city_en||p.city,p.city)}}<template v-if="p.distance_m!=null"> · {{p.distance_m}} m {{t('straight line','直线距离')}}</template></small></button></div><div v-if="m.emergency" class="sos-card"><div class="sos-calls"><a v-for="n in NUMBERS" :key="n.number" :href="'tel:'+n.number" class="sos-call"><b>{{n.number}}</b><span>{{t(n.en,n.zh)}}</span></a></div><p class="sos-note">{{t(NUMBERS_NOTE.en,NUMBERS_NOTE.zh)}}</p><small v-for="src in NUMBERS_NOTE.sources" :key="src.url" class="pay-src">{{t('Source: ','来源：')}}<a :href="src.url" target="_blank" rel="noopener">{{src.title}}</a><template v-if="src.date"> · {{src.date}}</template></small><small class="pay-src">{{t('Checked','核实于')}} {{NUMBERS_NOTE.checked}}</small><div class="sos-phrases"><button v-for="p in sosPhrases()" :key="p.id" type="button" class="sos-phrase" @click="openPhrase(p)"><span lang="zh">{{p.zh}}</span><small v-if="lang!=='zh'">{{p.en}}</small></button></div></div><div v-if="m.homeCard" class="home-card"><div class="home-card-head"><span class="route-icon" v-html="homeIcon"></span><div><strong>{{placeName(m.routeDest)}}</strong><small v-if="placeAddress(m.routeDest)">{{placeAddress(m.routeDest)}}</small></div></div><div class="taxi-actions"><template v-if="!m.homeFar"><a v-if="!m.homeOffline&&amapTaxiUrl(m)" class="taxi-amap" :href="amapTaxiUrl(m)" target="_blank" rel="noopener">{{t('Order in Amap','在高德打车')}} ↗</a><button type="button" class="taxi-card" @click="openDriver(m)">{{t('Show the driver','给司机看')}}</button></template><button type="button" class="home-change" :class="{'taxi-amap':m.homeFar}" @click="takeMeHome(true)">{{t('Change hotel','更换酒店')}}</button></div></div><div v-if="m.shot" class="shot-card">
<div v-if="m.shot.step" class="shot-step"><span class="shot-step-tag">{{m.shot.step.action==='done'?t('Done','完成'):t('Next','下一步')}}</span><p>{{t(m.shot.step.en,m.shot.step.zh)}}</p></div>
<p v-if="m.shot.warn" class="shot-warn">{{t(m.shot.warn.en,m.shot.warn.zh)}}</p>
<button v-if="shotImage(m)" type="button" class="shot-open" @click="openShot(m)" :aria-label="t('Open the screenshot full screen','全屏查看截图')"><ShotFrame :shot="m.shot" :image="shotImage(m)" :original="m.shot.original" maxh="62vh"></ShotFrame></button>
<p v-else class="shot-gone">{{t('Screenshots are not kept after the page reloads.','页面刷新后不保留截图。')}}</p>
<p v-if="m.shot.error" class="shot-gone">{{m.shot.error}}</p>
<div v-if="!m.shot.goal&&m.shot.boxes.length" class="shot-goals"><span>{{t('What do you want to do here? Tap one, or type it below.','你想在这里做什么？点一个，或在下面输入。')}}</span><div v-if="m.shot.goals?.length"><button v-for="(g,i) in m.shot.goals" :key="i" type="button" class="diet-chip" @click="askScreen(m,t(g.en,g.zh))">{{t(g.en,g.zh)}}</button></div></div>
<div class="taxi-actions"><button v-if="m.shot.goal&&m.shot.goal===screenGoal&&m.shot.step?.action!=='done'" type="button" class="taxi-amap" @click="pickScreen">{{t('Send the next screen','发送下一屏')}}</button><button v-if="shotImage(m)" type="button" class="taxi-card" @click="openShot(m)">{{t('Full screen','全屏')}}</button><button v-if="m.shot.boxes.some(b=>b.en)" type="button" class="taxi-card" @click="m.shot.original=!m.shot.original">{{m.shot.original?t('Show English','显示英文'):t('Show original','显示原文')}}</button><button v-if="m.shot.goal&&m.shot.goal===screenGoal" type="button" class="home-change" @click="stopScreen">{{t('Finish','结束')}}</button></div>
</div><div v-if="m.routes?.length" class="chat-routes"><article v-for="(r,i) in m.routes" :key="i" class="route-card" :class="{open:routeOpen(m,i)}">
<button type="button" class="route-head" @click="toggleRoute(m,i)" :aria-expanded="routeOpen(m,i)">
 <span class="route-time"><b>{{r.duration_min??'—'}}</b><small>{{t('min','分钟')}}</small></span>
 <span class="route-sum">
  <span v-if="r.tags?.length||r.alerts?.length" class="route-tags"><span v-for="tag in r.tags" class="route-tag">{{tagLabel(tag)}}</span><span v-for="a in r.alerts" class="route-tag risk" :class="a.severity">{{alertTag(a)}}</span></span>
  <span v-if="r.legs?.length" class="route-chips"><template v-for="(l,j) in r.legs" :key="j"><span v-if="j" class="route-sep" aria-hidden="true">›</span><span v-if="l.kind==='walk'" class="route-chip walk" :title="t('Walk','步行')"><span class="route-icon" v-html="walkIcon"></span>{{l.minutes??'—'}} {{t('min','分')}}</span><span v-else class="route-chip" :style="lineStyle(l)"><span class="route-icon" v-html="l.kind==='metro'?trainIcon:busIcon"></span>{{lineName(l)}}</span></template></span>
  <span class="route-meta">{{r.cost_cny===null?t('Fare unknown','票价未知'):'¥'+r.cost_cny}}<template v-if="r.transfers!=null"> · {{r.transfers?t(r.transfers+(r.transfers>1?' transfers':' transfer'),'换乘'+r.transfers+'次'):t('No transfers','无需换乘')}}</template><template v-if="r.walk_m!=null"> · {{t('walk','步行')}} {{dist(r.walk_m)}}</template></span>
 </span>
 <svg class="route-chevron" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M6 9l6 6 6-6"/></svg>
</button>
<p v-for="v in r.violations" class="route-warning">⚠ {{v}}</p><p v-for="v in r.unknown" class="route-warning">{{v}}</p>
<div v-if="r.alerts?.length&&routeOpen(m,i)" class="route-alerts"><p v-for="a in r.alerts" class="route-alert" :class="a.severity">{{t(a.en,a.zh)}}</p><div v-if="m.taxiCost>0&&r.alerts.some(a=>a.severity==='stop'||a.kind==='long_walk')" class="route-taxi"><p><span class="route-icon" v-html="taxiIcon"></span>{{t('Taxi instead: about ¥'+m.taxiCost+' (Amap estimate)','改打车：约¥'+m.taxiCost+'（高德估价）')}}</p><div class="taxi-actions"><a v-if="amapTaxiUrl(m)" class="taxi-amap" :href="amapTaxiUrl(m)" target="_blank" rel="noopener">{{t('Order in Amap','在高德打车')}} ↗</a><button type="button" class="taxi-card" @click="openDriver(m)">{{t('Show the driver','给司机看')}}</button></div></div></div>
<ol v-if="routeOpen(m,i)&&r.legs?.length" class="route-timeline">
 <li class="tl-node tl-start"><span class="tl-dot"></span><small>{{t('Start','出发')}}</small><b>{{m.routeFrom?t(m.routeFromEn||m.routeFrom,m.routeFrom):t('Your starting point','起点')}}</b></li>
 <template v-for="(l,j) in r.legs" :key="j">
  <li v-if="l.kind==='walk'" class="tl-walk"><span class="route-icon" v-html="walkIcon"></span><span><b>{{t('Walk','步行')}} {{dist(l.distance_m)}}</b><template v-if="l.minutes"> · {{t('about','约')}} {{l.minutes}} {{t('min','分钟')}}</template><small>{{walkTarget(r.legs,j)}}</small></span></li>
  <li v-else class="tl-ride" :style="lineStyle(l,true)">
   <div v-if="l.entrance" class="tl-gate"><span>{{t('Go in at','从这里进站')}}</span><b>{{t(l.entrance.en||l.entrance.zh,l.entrance.zh)}}</b></div>
   <details v-if="m.gate&&firstMetro(r.legs)===j" class="tl-pay"><summary><span class="route-icon" v-html="cardIcon"></span>{{t('How to get through the gate','怎么刷闸进站')}}</summary>
    <ol><li v-for="o in m.gate.options" :key="o.id"><b>{{t(o.title_en,o.title_zh)}}</b><p v-for="(s,k) in t(o.steps_en,o.steps_zh)" :key="k">{{s}}</p>
     <small v-for="src in o.sources" :key="src.id" class="pay-src">{{t('Source: ','来源：')}}<a :href="src.url" target="_blank" rel="noopener">{{src.title}}</a><template v-if="src.published_at"> · {{src.published_at}}</template></small>
     <small v-if="!o.sources.length" class="pay-src unchecked">{{t('Common practice, not confirmed by an official source. Follow the signs at the station.','常见做法，未经官方来源确认，请以车站标识为准。')}}</small></li></ol>
    <p class="pay-security"><b>{{t('Security check','安检')}}</b> {{t(m.gate.security.en,m.gate.security.zh)}} <small v-for="src in m.gate.security.sources" :key="src.id" class="pay-src">{{t('Source: ','来源：')}}<a :href="src.url" target="_blank" rel="noopener">{{src.title}}</a></small><small v-if="!m.gate.security.sources.length" class="pay-src unchecked">{{t('Not confirmed by an official source.','未经官方来源确认。')}}</small></p>
    <small class="pay-checked">{{t('Checked','核实于')}} {{m.gate.checked_at}}<template v-if="m.gate.stale"> · {{t('may be out of date','可能已过时')}}</template></small>
   </details>
   <div class="tl-station"><span class="tl-dot"></span><div><b>{{stop(l,'from')}}</b></div><em>{{boardLabel(r.legs,j)}}</em></div>
   <div class="tl-line"><span class="route-chip" :style="lineStyle(l)"><span class="route-icon" v-html="l.kind==='metro'?trainIcon:busIcon"></span>{{lineName(l)}}</span><span v-if="l.towards_zh" class="tl-towards">{{t('towards','开往')}} <b>{{stop(l,'towards')}}</b></span><small><template v-if="l.stops">{{t(l.stops+(l.stops>1?' stops':' stop'),l.stops+'站')}}</template><template v-if="l.minutes"> · {{l.minutes}} {{t('min','分钟')}}</template><template v-if="l.last_train"> · {{t('last train','末班车')}} {{l.last_train}}</template></small><small v-if="l.alternatives?.length">{{t('Also goes there:','也可乘坐：')}} {{t((l.alternatives_en||l.alternatives).join(' / '),l.alternatives.join(' / '))}}</small></div>
   <div class="tl-station"><span class="tl-dot"></span><div><b>{{stop(l,'to')}}</b></div><em>{{t('Get off','下车')}}</em></div>
   <div v-if="l.exit" class="tl-gate"><span>{{t('Leave by','从这里出站')}}</span><b>{{t(l.exit.en||l.exit.zh,l.exit.zh)}}</b></div>
  </li>
 </template>
 <li class="tl-node tl-end"><span class="tl-dot"></span><small>{{t('Arrive','到达')}}</small><b>{{m.routeTo?t(m.routeToEn||m.routeTo,m.routeTo):t('Destination','终点')}}</b></li>
</ol>
<ul v-else-if="routeOpen(m,i)" class="route-plain"><li v-for="step in (lang!=='zh'&&r.steps_en)||r.steps">{{step}}</li></ul>
<details v-if="routeOpen(m,i)&&r.notices?.length" class="route-notice" @toggle="openNotices(r,$event)"><summary>{{t('Service notice from AMap','高德出行提示')}}</summary><template v-for="(n,k) in r.notices" :key="k"><p v-if="lang==='zh'||typeof n==='string'">{{typeof n==='string'?n:n.zh}}</p><template v-else><p v-if="n.en">{{n.en}}</p><p v-else-if="n.loading" class="route-notice-muted">{{t('Translating…','翻译中…')}}</p><p v-else-if="n.tried" class="route-notice-muted">{{t('Translation unavailable. Original:','暂无翻译，原文：')}}</p><p v-if="!n.en&&n.tried" class="route-notice-zh" lang="zh">{{n.zh}}</p></template></template></details>
</article><small>{{t('Source: AMap · times and fares may change. Check service hours before you go.','来源：高德地图 · 时间与票价可能变化，出发前请核实运营时间。')}}</small></div><div v-if="m.card" class="chat-card"><strong>{{t('Show this to staff','请给工作人员看')}}</strong><p class="chat-card-zh">{{m.card.zh}}</p><p>{{m.card.en}}</p><div v-if="m.order?.items?.some(i=>i.drink)" class="order-choices"><template v-for="(it,i) in m.order.items" :key="i"><div v-if="it.drink" class="order-choice-item"><b v-if="m.order.items.filter(x=>x.drink).length>1">{{t(it.en,it.zh)}}</b><div v-for="kind in ['sugar','ice']" :key="kind" class="menu-diet"><span class="menu-diet-label">{{kind==='sugar'?t('Sugar','糖度'):t('Ice','冰量')}}</span><button v-for="c in m.order.choices[kind]" :key="c.zh" type="button" class="diet-chip order-chip" :class="{on:it[kind]?.[0]===c.zh}" :aria-pressed="it[kind]?.[0]===c.zh" @click="pickChoice(m,i,kind,c)">{{t(c.label,c.zh)}}</button></div></div></template></div><div><button v-if="m.orderCard" class="primary" @click="showCard(m.card)">{{t('Show staff','给店员看')}}</button><button @click="speak(m.card.zh,'zh-CN')">{{t('Read Chinese','朗读中文')}}</button><button @click="speak(m.card.en,'en-US')">{{t('Read English','朗读英文')}}</button><button @click="copy(m.card)">{{t('Copy','复制')}}</button></div></div><div v-if="m.menu?.length" class="menu-check">
<div class="menu-diet"><span class="menu-diet-label">{{t('Check for','检查')}}</span><button v-for="[code,en,zh] in ALLERGY_CHOICES" :key="code" type="button" class="diet-chip" :class="{on:hasDiet('allergies',code)}" :aria-pressed="hasDiet('allergies',code)" @click="toggleDiet(m,'allergies',code)">{{t(en,zh)}}</button><button v-for="[code,en,zh] in DIET_CHOICES" :key="code" type="button" class="diet-chip diet" :class="{on:hasDiet('dietary',code)}" :aria-pressed="hasDiet('dietary',code)" @click="toggleDiet(m,'dietary',code)">{{t(en,zh)}}</button></div> <div class="menu-diet menu-avoid"><span class="menu-diet-label">{{t("Don't eat",'不吃')}}</span><button v-for="[code,en,zh] in AVOID_CHOICES" :key="code" type="button" class="diet-chip diet" :class="{on:hasDiet('dietary',code)}" :aria-pressed="hasDiet('dietary',code)" @click="toggleDiet(m,'dietary',code)">{{t(en,zh)}}</button></div> <div class="menu-diet menu-spice"><span class="menu-diet-label">{{t('Spice','辣度')}}</span><button v-for="[level,en,zh] in SPICE_CHOICES" :key="level" type="button" class="diet-chip spice" :class="{on:state.spice===level}" :aria-pressed="state.spice===level" @click="setSpice(m,level)">{{t(en,zh)}}</button></div>
<p class="menu-note">{{m.menuBusy?t('Reading the dishes…','正在分析菜品…'):m.menuError?t('Could not check the dishes: ','无法分析菜品：')+m.menuError:t('Flags are guesses from the dish name. The order card asks staff to confirm.','标记是根据菜名推测的，点餐卡会请店员确认。')}}</p>
<ul class="menu-dishes"><li v-for="(item,i) in m.menu" :key="i" class="menu-dish" :class="[dishWorst(item),{picked:item.qty>0}]">
<div class="dish-main"><div class="dish-title"><strong>{{dishName(item)}}</strong><span v-if="dishPrice(item)" class="dish-price">{{dishPrice(item)}}</span></div>
<p v-if="lang!=='zh'&&item.desc" class="dish-desc">{{item.desc}}</p>
<div v-if="item.flags?.length||item.spicy" class="dish-flags"><span v-for="f in item.flags" :key="f.code" class="dish-flag" :class="f.severity">{{t(f.en,f.zh)}}</span><span v-if="item.spicy" class="dish-flag spicy">{{spicyLabel(item.spicy)}}</span></div></div>
<div class="dish-qty"><button v-if="item.qty" type="button" :aria-label="t('One less','减一份')" @click="dishQty(item,-1)">−</button><span v-if="item.qty">{{item.qty}}</span><button type="button" :aria-label="t('Add','加一份')" @click="dishQty(item,1)">+</button></div>
</li></ul>
<button v-if="menuPicked(m).length" type="button" class="menu-order" :disabled="m.orderBusy" @click="makeOrder(m)">{{t('Make order card','生成点餐卡')}} · {{menuPicked(m).reduce((n,i)=>n+i.qty,0)}} {{t('items','份')}}</button>
</div><div class="chat-action-row"><button v-if="m.findNear" @click="findNear(m.findNear)">{{t('Find one near me','找附近的店')}}</button><button v-if="m.action==='login'&&!user" @click="emit('auth')">{{t('Sign in / register','登录／注册')}}</button><button v-if="m.action==='search_candidate'&&state.scenario==='food'&&state.city&&!task?.candidate" @click="mapSearch('candidate',state.dietary?.includes('vegetarian')?'素食餐厅':'餐厅')">{{t('Find restaurants','搜索餐厅')}}</button><template v-if="m.action==='route_modes'"><button @click="route('transit')">{{t('Transit','公交／地铁')}}</button><button @click="route('walk')">{{t('Walking','步行')}}</button></template></div></div></div><div v-if="busy||imageBusy" class="chat-turn assistant"><div class="assistant-label"><span class="assistant-avatar">✦</span><strong>{{t('Your companion','随行助手')}}</strong></div><div class="chat-bubble thinking">{{t('Thinking…','正在处理…')}}</div></div></div>
 <p v-if="!online" class="chat-offline">{{t('Offline. Maps, routes and answers need internet; your hotel card and SOS phrases still work.','没有网络。地图、路线和回答需要联网；酒店卡片和紧急求助仍可使用。')}}</p>
 <div class="chat-quick"><button type="button" class="chat-quick-btn sos" @click="emergency"><span class="route-icon" v-html="sosIcon"></span>SOS</button><button type="button" class="chat-quick-btn" :disabled="busy" @click="takeMeHome()"><span class="route-icon" v-html="homeIcon"></span>{{home?t('Take me home','带我回酒店'):t('Set my hotel','设置我的酒店')}}</button><button type="button" class="chat-quick-btn" :disabled="busy||imageBusy" @click="pickScreen"><span class="route-icon" v-html="phoneIcon"></span>{{t('Help with a screen','截图求助')}}</button><input ref="screenInput" type="file" accept="image/png,image/jpeg,image/webp" hidden @change="uploadScreen"></div><div class="chat-composer" dir="ltr"><label class="chat-icon" :title="t('Upload menu image','上传菜单图片')" :aria-label="t('Upload menu image','上传菜单图片')"><span v-html="folder"></span><input ref="fileInput" type="file" accept="image/jpeg,image/png,image/webp" @change="upload" hidden :disabled="imageBusy"></label><textarea v-model="input" rows="1" :placeholder="t('Tell me what you need…','说说你的需要…')" @keydown.enter.exact.prevent="send()"></textarea><button class="chat-icon" @click="voice" :disabled="transcribing" :aria-label="recording?t('Stop recording','停止录音'):t('Voice input','语音输入')" :title="recording?t('Stop recording','停止录音'):t('Voice input','语音输入')" :class="{recording}"><span v-html="mic"></span></button><button class="chat-send" @click="send()" :disabled="busy||!input.trim()" :aria-label="t('Send','发送')">↑</button></div><small v-if="recording" class="chat-recording">{{t('Listening… Tap the microphone when you are done.','正在聆听，说完后点击麦克风。')}}</small><small v-else-if="transcribing" class="chat-recording">{{t('Writing down what you said…','正在转写你说的话……')}}</small></div>`}
