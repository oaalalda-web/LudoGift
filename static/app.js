const tg=window.Telegram?.WebApp;
alert("Telegram: "+!!window.Telegram+"\nWebApp: "+!!tg+"\nInitData: "+(tg?.initData?.length||0));
console.log("Telegram:", window.Telegram);
console.log("WebApp:", tg);
console.log("initData:", tg?.initData);
if(tg){tg.ready();tg.expand();tg.setHeaderColor?.("#090806");tg.setBackgroundColor?.("#090806");}") || "", profile=null, crashGame=null, crashTimer=null, multiplier=1;
let initData=tg?.initData || new URLSearchParams(window.location.search).get("tgWebAppData") || new URLSearchParams(window.location.search).get("tgwebappdata") || "", profile=null, crashGame=null, crashTimer=null, multiplier=1;
async function api(path,method="GET",body){let r=await fetch(path,{method,headers,...(body?{body:JSON.stringify(body)}:{})});let d=await r.json();if(!r.ok)throw Error(d.detail||"Ошибка сервера");return d}
function toast(t){let e=document.getElementById("toast");e.textContent=t;e.classList.add("show");setTimeout(()=>e.classList.remove("show"),2400)}
function showPage(p){document.querySelectorAll(".page").forEach(x=>x.classList.remove("active"));document.getElementById(p).classList.add("active");document.querySelectorAll(".nav").forEach(x=>x.classList.toggle("active",x.dataset.page===p));if(p==="leaders")loadLeaders();if(p==="profile")loadProfile();if(p==="inventory")loadInventory()}
function openModal(html){document.getElementById("modalContent").innerHTML=html;document.getElementById("modal").classList.remove("hidden")}
function closeModal(){document.getElementById("modal").classList.add("hidden")}
function openGame(type){
 if(type==="case"){showPage("cases");return}
 const names={case:"🎁 Открыть кейс",upgrade:"⬆️ Апгрейд подарка",crash:"📈 Краш",battle:"⚔️ Битва",keno:"🔢 Кено",limbo:"🚀 Лимбо",slot:"🎰 Мини-слот",cards:"🃏 Карты",darts:"🎯 Дартс",cow:"🐄 Коровка",plinko:"🔴 Плинко"};
 let content=`<h2>${names[type]}</h2><p>Выбери ставку в игровых звёздах. Результат рассчитывается на сервере.</p><label>Ставка ⭐</label><input id="bet" type="number" min="1" max="1000000" value="10" inputmode="numeric">`;
 if(type==="upgrade")content+=`<label>Цель апгрейда</label><select id="target"><option value="rare">Редкий · шанс 45% · x2</option><option value="epic">Эпический · шанс 22% · x4</option><option value="legendary">Легендарный · шанс 8% · x10</option></select>`;
 if(type==="limbo")content+=`<label>Целевой множитель</label><input id="targetMult" type="number" min="1.1" max="20" step=".1" value="2">`;
 if(type==="cards")content+=`<label>Выбери цвет карты</label><select id="cardChoice"><option value="red">🔴 Красная</option><option value="black">⚫ Чёрная</option></select>`;
 if(type==="crash")content+=`<p>Множитель растёт. Нажми «Забрать», пока раунд не завершился.</p>`;
 content+=`<button class="gold-btn" onclick="play('${type}')">${type==="crash"?"Начать раунд":"Играть"}</button><div id="gameResult"></div>`;
 openModal(content)
}
async function play(type){
 const amount=Number(document.getElementById("bet").value);if(!Number.isInteger(amount)||amount<1||amount>1000000)return toast("Введи корректную ставку");
 try{
  if(type==="crash"){
   const d=await api("/api/crash/start","POST",{amount});crashGame=d.game_id;multiplier=1;refreshBalance(d.balance);
   document.getElementById("gameResult").innerHTML=`<div class="result" id="mult">1.00x</div><button class="gold-btn" id="cash" onclick="cashout()">Забрать выигрыш</button>`;
   let start=Date.now();clearInterval(crashTimer);crashTimer=setInterval(()=>{multiplier=1+((Date.now()-start)/1000)*.12;let m=document.getElementById("mult");if(m)m.textContent=multiplier.toFixed(2)+"x";},100);
   toast("Раунд начался");return;
  }
  let d;
  if(["keno","limbo","slot","cards","darts","cow","plinko"].includes(type)){
    let body={amount};
    if(type==="limbo")body.target=Number(document.getElementById("targetMult").value);
    if(type==="cards")body.choice=document.getElementById("cardChoice").value;
    d=await api("/api/game/"+type,"POST",body);
  }else{
    let endpoint={case:"/api/case",upgrade:"/api/upgrade",battle:"/api/battle"}[type];
    let body={amount};if(type==="upgrade")body.target=document.getElementById("target").value;
    d=await api(endpoint,"POST",body);
  }
  let won=type==="case"?d.prize>0:!!(d.win);
  const winAmount=type==="case"?d.prize:d.payout;
  let detail="";
  if(type==="keno")detail=`Совпадений: ${d.hits}/10 · Числа: ${d.numbers.join(", ")}`;
  if(type==="limbo")detail=`Цель ${d.target.toFixed(1)}x`;
  if(type==="slot")detail=d.reels.join("  ");
  if(type==="cards")detail=`Выпала ${d.card==="red"?"🔴 красная":"⚫ чёрная"} карта`;
  if(type==="darts")detail=`Очки: ${d.score}`;
  if(type==="cow")detail=d.cow;
  if(type==="plinko")detail=`Корзина ${d.bucket+1} · ${d.multiplier}x`;
  if(type==="case")detail=d.message;
  if(type==="upgrade")detail="Апгрейд "+(won?"успешен":"не удался");
  if(type==="battle")detail=won?"Победа в битве!":"В этот раз не повезло";
  document.getElementById("gameResult").innerHTML=`<div class="result">${won?"+"+winAmount:"0"} ⭐</div><p style="text-align:center">${detail}</p>`;
  refreshBalance(d.balance);
 }catch(e){toast(e.message)}
}
async function cashout(){if(!crashGame)return;clearInterval(crashTimer);try{let d=await api("/api/crash/cashout","POST",{game_id:crashGame,multiplier:Number(multiplier.toFixed(2))});document.getElementById("gameResult").innerHTML=`<div class="result">${d.win?"+"+d.payout:"0"} ⭐</div><p style="text-align:center">${d.win?"Успешно забрано!":"График упал. Попробуй ещё раз."}</p>`;refreshBalance(d.balance);crashGame=null}catch(e){toast(e.message)}}

const CASE_LABELS={starter:"Стартовый кейс",gold:"Золотой кейс",diamond:"Алмазный кейс"};
async function openCase(kind){
 const prices={starter:25,gold:100,diamond:250};
 openModal(`<h2>🎁 ${CASE_LABELS[kind]}</h2><p>Стоимость открытия — ${prices[kind]} ⭐. Внутри могут быть звёзды или коллекционный предмет.</p><button class="gold-btn" onclick="confirmOpenCase('${kind}')">Открыть за ${prices[kind]} ⭐</button>`);
}
async function confirmOpenCase(kind){
 try{const d=await api("/api/case","POST",{case_type:kind});refreshBalance(d.balance);
  const reward=d.item?`<div class="drop-reveal"><div>${d.item.emoji}</div><h3>${esc(d.item.name)}</h3><span>${esc(d.item.rarity)}</span><p>Цена продажи: ${d.item.sell_value} ⭐</p></div>`:`<div class="result">${d.prize>0?"+"+d.prize:"0"} ⭐</div><p style="text-align:center">${esc(d.message)}</p>`;
  document.getElementById("modalContent").innerHTML=`<h2>🎉 Результат открытия</h2>${reward}<button class="gold-btn" onclick="closeModal();loadInventory()">Готово</button>`;
 }catch(e){toast(e.message)}
}
async function loadInventory(){
 const el=document.getElementById("inventoryList");if(!el)return;
 try{const d=await api("/api/inventory");el.innerHTML=d.items.map(x=>`<div class="inventory-item"><div class="inventory-art">${x.emoji}</div><div class="inventory-info"><b>${esc(x.item_name)}</b><small>${esc(x.rarity)} · Можно продать за ${x.sell_value} ⭐</small></div><button class="gold-btn" onclick="sellItem(${x.id})">Продать</button></div>`).join("")||`<div class="empty-state">💎<b>Пока пусто</b><small>Открой кейс, чтобы получить первый предмет</small><button class="dark-btn" onclick="showPage('cases')">К кейсам</button></div>`;
 }catch(e){el.textContent=e.message}
}
async function sellItem(id){try{const d=await api(`/api/inventory/${id}/sell`,"POST",{});refreshBalance(d.balance);toast(`Продано за ${d.amount} ⭐`);loadInventory();}catch(e){toast(e.message)}}

async function deposit(){openModal(`<h2>⭐ Пополнение</h2><p>Оплата проходит через встроенный счёт Mechagram в звёздах XTR.</p><label>Количество звёзд</label><input id="depAmount" type="number" min="1" max="100000" value="100"><button class="gold-btn" onclick="makeDeposit()">Перейти к оплате</button>`)}
async function makeDeposit(){try{let amount=Number(document.getElementById("depAmount").value);let d=await api("/api/deposit","POST",{amount});tg?.openInvoice?tg.openInvoice(d.url,s=>{if(s==="paid"){toast("Оплата принята, обнови профиль");setTimeout(loadProfile,1500)}}):window.open(d.url,"_blank");closeModal()}catch(e){toast(e.message)}}
async function withdraw(){openModal(`<h2>↗ Заявка на вывод</h2><p>Укажи сумму и реквизиты/контакт для связи. Заявка поступит владельцу на подтверждение.</p><label>Сумма ⭐</label><input id="wdAmount" type="number" min="1" value="50"><label>Куда / контакт</label><input id="wdDest" placeholder="@username или реквизиты"><button class="gold-btn" onclick="sendWithdraw()">Отправить заявку</button>`)}
async function sendWithdraw(){try{let d=await api("/api/withdraw","POST",{amount:Number(document.getElementById("wdAmount").value),destination:document.getElementById("wdDest").value});closeModal();toast("Заявка отправлена владельцу");refreshBalance(d.balance)}catch(e){toast(e.message)}}
function refreshBalance(b){document.getElementById("topBalance").textContent="⭐ "+b;if(profile){profile.balance=b;document.getElementById("profileBalance").textContent=b+" ⭐"}}
async function loadProfile(){try{profile=await api("/api/profile");document.getElementById("topBalance").textContent="⭐ "+profile.balance;document.getElementById("profileName").textContent=profile.name;document.getElementById("profileUser").textContent=profile.username?"@"+profile.username:"ID "+profile.id;document.getElementById("profileBalance").textContent=profile.balance+" ⭐";document.getElementById("bestWin").textContent=profile.best_win+" ⭐";document.getElementById("totalWon").textContent=profile.total_won+" ⭐";document.getElementById("totalLost").textContent=profile.total_lost+" ⭐";document.getElementById("history").innerHTML=profile.history.map(x=>`<div class="history-row"><span>${esc(x.note||x.kind)}<br><small>${new Date(x.created_at*1000).toLocaleString("ru-RU")}</small></span><b>${x.amount>0?"+":""}${x.amount} ⭐</b></div>`).join("")||"<p>Операций пока нет</p>"}catch(e){toast(e.message)}}
async function loadLeaders(){try{let d=await api("/api/leaderboard");let html=d.leaders.map((x,i)=>leaderHTML(x,i)).join("")||"<p>Пока нет победителей</p>";document.getElementById("leaderList").innerHTML=html;document.getElementById("homeLeaders").innerHTML=d.leaders.slice(0,3).map((x,i)=>leaderHTML(x,i)).join("");document.getElementById("tickerText").textContent=d.leaders.slice(0,5).map(x=>`${x.first_name}: ${x.best_win} ⭐`).join("   ·   ")||"Будь первым в таблице!"}catch(e){document.getElementById("tickerText").textContent="Стань первым победителем!"}}
function leaderHTML(x,i){return `<div class="leader-row"><div class="rank">${i+1}</div><div class="leader-info"><b>${esc(x.first_name||"Игрок")}</b><small>${x.username?"@"+esc(x.username):"Игрок LudoGift"}</small></div><div class="leader-win">🏆 ${x.best_win} ⭐</div></div>`}
function esc(s){return String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]))}
async function adminLogin(){openModal(`<h2>🔐 Доступ администратора</h2><p>Введи секретное слово.</p><input id="adminPass" type="password" placeholder="Секретное слово"><button class="gold-btn" onclick="unlockAdmin()">Войти</button>`)}
async function unlockAdmin(){try{await api("/api/admin/unlock","POST",{password:document.getElementById("adminPass").value});closeModal();document.getElementById("adminPanel").classList.remove("hidden");loadAdminOverview();toast("Доступ разрешён")}catch(e){toast(e.message)}}
async function grantBalance(){try{await api("/api/admin/grant","POST",{user_id:Number(document.getElementById("adminUser").value),amount:Number(document.getElementById("adminAmount").value)});toast("Баланс изменён")}catch(e){toast(e.message)}}
async function saveBoost(){try{await api("/api/admin/boost","POST",{multiplier:Number(document.getElementById("boostValue").value)});toast("Буст сохранён")}catch(e){toast(e.message)}}
async function streamer(){try{await api("/api/admin/streamer","POST",{user_id:Number(document.getElementById("streamerId").value),enabled:true});toast("Статус выдан")}catch(e){toast(e.message)}}
async function toggleAuto(){try{await api("/api/admin/auto-withdraw","POST",{enabled:document.getElementById("autoWithdraw").checked});toast("Настройка сохранена")}catch(e){toast(e.message)}}
async function loadWithdrawals(){try{let d=await api("/api/admin/withdrawals");document.getElementById("withdrawAdminList").innerHTML=d.requests.map(w=>`<div class="admin-request">#${w.id} · ${esc(w.first_name)} (@${esc(w.username)})<br>${w.amount} ⭐ · ${esc(w.destination)}<br><button onclick="withdrawAction(${w.id},'approve')">✅ Выдано</button><button onclick="withdrawAction(${w.id},'cancel')">❌ Отмена</button></div>`).join("")||"Заявок нет"}catch(e){toast(e.message)}}
async function withdrawAction(id,action){try{await api(`/api/admin/withdrawals/${id}/${action}`,"POST",{});loadWithdrawals();toast("Готово")}catch(e){toast(e.message)}}
async function loadAdminOverview(){
 try{let d=await api("/api/admin/overview");document.getElementById("adminStats").innerHTML=`<div>Игроков <b>${d.users}</b></div><div>Баланс игроков <b>${d.total_balance} ⭐</b></div><div>Ставки <b>${d.wagers} ⭐</b></div><div>Выплаты <b>${d.wins} ⭐</b></div>`;
 const auto=document.getElementById("autoWithdraw");if(auto)auto.checked=!!d.auto_withdraw;
 document.getElementById("adminManagers").classList.toggle("hidden",!d.is_owner);if(d.is_owner)loadAdmins();
 document.getElementById("playerLookup").innerHTML=d.players.map(p=>`<div class="admin-request">${esc(p.first_name)} · ID ${p.user_id} · ${p.balance} ⭐</div>`).join("")||"Игроков пока нет";
 }catch(e){toast(e.message)}
}
async function loadAdmins(){try{const d=await api("/api/admin/admins");document.getElementById("adminManagersList").innerHTML=d.admins.map(a=>`<div class="admin-request">👑 ${esc(a.first_name||"Игрок")} · @${esc(a.username||"—")}<br>ID ${a.user_id}<br><button class="dark-btn" onclick="removeAdmin(${a.user_id})">Снять права</button></div>`).join("")||"Дополнительных администраторов нет"}catch(e){toast(e.message)}}
async function addAdmin(){const identifier=document.getElementById("newAdminIdentifier").value.trim();if(!identifier)return toast("Введи ID или @username");try{const d=await api("/api/admin/admins","POST",{identifier});document.getElementById("newAdminIdentifier").value="";toast(`Администратор добавлен · ID ${d.user_id}`);loadAdmins()}catch(e){toast(e.message)}}
async function removeAdmin(id){if(!confirm(`Снять права администратора у ID ${id}?`))return;try{await api(`/api/admin/admins/${id}`,"DELETE");toast("Права сняты");loadAdmins()}catch(e){toast(e.message)}}
async function lookupPlayer(){try{let d=await api("/api/admin/player","POST",{user_id:Number(document.getElementById("lookupUser").value)});let p=d.player;document.getElementById("playerLookup").innerHTML=`<div class="admin-request"><b>${esc(p.first_name)}</b> · @${esc(p.username)}<br>ID ${p.user_id} · Баланс ${p.balance} ⭐<br>Лучшая победа ${p.best_win} ⭐ · Выиграно ${p.total_won} ⭐ · Проиграно ${p.total_lost} ⭐</div>`}catch(e){toast(e.message)}}
(async()=>{if(!initData){document.querySelector("main").innerHTML='<div class="page active"><h2>Открой LudoGift через Mechagram</h2><p>Для безопасного входа приложение должно быть открыто из кнопки бота.</p></div>';return}await loadProfile();await loadLeaders();await loadInventory()})();

let latestBroadcastId=null, broadcastRefresh=null;
async function startBroadcast(){
 const message=document.getElementById("broadcastMessage").value.trim();
 const photo_url=document.getElementById("broadcastPhoto").value.trim();
 const button_text=document.getElementById("broadcastButtonText").value.trim();
 const button_url=document.getElementById("broadcastButtonUrl").value.trim();
 if(!message)return toast("Напиши текст рассылки");
 if(Boolean(button_text)!==Boolean(button_url))return toast("Заполни текст кнопки и ссылку");
 try{
  const draft=await api("/api/admin/broadcast/create","POST",{message,photo_url,button_text,button_url});
  latestBroadcastId=draft.id;
  const preview=message.length>500?message.slice(0,500)+"…":message;
  const ok=confirm(`ПРЕДПРОСМОТР РАССЫЛКИ\n\n${preview}\n\nПолучателей: ${draft.recipients}. Отправить сейчас?`);
  if(!ok){toast("Рассылка сохранена как черновик");await loadBroadcastStatus();return}
  await api(`/api/admin/broadcast/${draft.id}/start`,"POST",{});
  toast("Рассылка запущена");loadBroadcastStatus();
  if(broadcastRefresh)clearInterval(broadcastRefresh);
  broadcastRefresh=setInterval(loadBroadcastStatus,3000);
 }catch(e){toast(e.message)}
}
async function stopBroadcast(){try{await api("/api/admin/broadcast/stop-latest","POST",{});toast("Остановка запрошена");loadBroadcastStatus()}catch(e){toast(e.message)}}
async function loadBroadcastStatus(){
 try{const d=await api("/api/admin/broadcast/status");const el=document.getElementById("broadcastStatus");if(!el)return;
  if(!d.latest){el.textContent=`Пользователей в базе: ${d.users}. Рассылок пока нет`;return}
  const b=d.latest;latestBroadcastId=b.id;
  el.innerHTML=`<b>Рассылка #${b.id}</b><br>Статус: ${esc(b.status)}<br>Получателей: ${b.total||d.users}<br>Отправлено: ${b.sent} · Ошибок: ${b.failed}`;
  if(b.status!=="running"&&broadcastRefresh){clearInterval(broadcastRefresh);broadcastRefresh=null}
 }catch(e){toast(e.message)}
}
