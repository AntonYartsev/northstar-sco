(() => {
  "use strict";
  const dictionaries=window.NORTHSTAR_LOCALES;
  // Bind the morning brief with the existing locale switcher.
  const morning = {
    es: ["Conectando con SCO…", "Lunes por la mañana,", "todo listo.", "Exposición prevista"],
    fr: ["Connexion à SCO…", "Lundi matin,", "tout est prêt.", "Exposition prévue"],
    de: ["Verbindung mit SCO…", "Montagmorgen,", "alles im Griff.", "Prognostiziertes Risiko"],
    "pt-BR": ["Conectando ao SCO…", "Segunda de manhã,", "tudo pronto.", "Exposição prevista"],
    "zh-CN": ["正在连接 SCO…", "周一早晨，", "一切就绪。", "预测风险金额"],
    ja: ["SCO に接続中…", "月曜の朝、", "準備完了。", "予測リスク額"],
    ar: ["جارٍ الاتصال بـ SCO…", "صباح الاثنين،", "كل شيء جاهز.", "التعرض المتوقع للمخاطر"],
    bg: ["Свързване със SCO…", "Понеделник сутрин,", "всичко е готово.", "Прогнозна експозиция"],
    "sr-Latn": ["Povezivanje sa SCO…", "Ponedeljak ujutru,", "sve je spremno.", "Procenjena izloženost"],
    "sr-Cyrl": ["Повезивање са SCO…", "Понедељак ујутру,", "све је спремно.", "Процењена изложеност"]
  };
  for (const [id, [connecting, day, ready, risk]] of Object.entries(morning)) {
    Object.assign(dictionaries[id], {"Connecting to SCO…": connecting, "Monday morning,": day, "sorted.": ready, "Forecast exposure": risk});
  }
  // Extend the existing bindings before scanning text and accessible names.
  const materials = {
  "es": {
    "Humidity risk": "Riesgo de humedad",
    "Inbound value at risk": "Valor entrante en riesgo",
    "Late inbound lines": "Líneas de entrada retrasadas",
    "Peak RH": "HR máxima",
    "Not loaded": "Sin cargar",
    "Rotate": "Girar",
    "lots": "lotes",
    "firm orders at risk": "pedidos firmes en riesgo",
    "impacted inbound lines": "líneas de entrada afectadas",
    "suppliers": "proveedores",
    "SCO issues": "incidencias de SCO",
    "No cycle": "Sin ciclo",
    "Refresh live brief": "Actualizar resumen",
    "Priority queue": "Cola de prioridades",
    "live signals": "señales en vivo",
    "Unavailable · SCO disconnected": "No disponible · SCO desconectado",
    "Context": "Contexto"
  },
  "pt-BR": {
    "Humidity risk": "Risco de umidade",
    "Inbound value at risk": "Valor de entrada em risco",
    "Late inbound lines": "Linhas de entrada atrasadas",
    "Peak RH": "UR máxima",
    "Not loaded": "Não carregado",
    "Rotate": "Girar",
    "lots": "lotes",
    "firm orders at risk": "pedidos firmes em risco",
    "impacted inbound lines": "linhas de entrada afetadas",
    "suppliers": "fornecedores",
    "SCO issues": "ocorrências no SCO",
    "No cycle": "Sem ciclo",
    "Refresh live brief": "Atualizar resumo",
    "Priority queue": "Fila de prioridades",
    "live signals": "sinais ao vivo",
    "Unavailable · SCO disconnected": "Indisponível · SCO desconectado",
    "Context": "Contexto"
  },
  "fr": {
    "Humidity risk": "Risque lié à l’humidité",
    "Inbound value at risk": "Valeur entrante à risque",
    "Late inbound lines": "Lignes de réception en retard",
    "Peak RH": "HR maximale",
    "Not loaded": "Non chargé",
    "Rotate": "Faire pivoter",
    "lots": "lots",
    "firm orders at risk": "commandes fermes à risque",
    "impacted inbound lines": "lignes de réception touchées",
    "suppliers": "fournisseurs",
    "SCO issues": "incidents SCO",
    "No cycle": "Aucun cycle",
    "Refresh live brief": "Actualiser le bilan",
    "Priority queue": "File des priorités",
    "live signals": "signaux en direct",
    "Unavailable · SCO disconnected": "Indisponible · SCO déconnecté",
    "Context": "Contexte"
  },
  "zh-CN": {
    "Humidity risk": "湿度风险",
    "Inbound value at risk": "入库风险金额",
    "Late inbound lines": "逾期入库行",
    "Peak RH": "相对湿度峰值",
    "Not loaded": "未加载",
    "Rotate": "旋转",
    "lots": "批次",
    "firm orders at risk": "有风险的已确认订单",
    "impacted inbound lines": "受影响的入库行",
    "suppliers": "供应商",
    "SCO issues": "SCO 问题",
    "No cycle": "无周期",
    "Refresh live brief": "刷新简报",
    "Priority queue": "优先队列",
    "live signals": "实时信号",
    "Unavailable · SCO disconnected": "不可用 · SCO 已断开",
    "Context": "上下文"
  },
  "ja": {
    "Humidity risk": "湿度リスク",
    "Inbound value at risk": "入荷リスク金額",
    "Late inbound lines": "入荷遅延明細",
    "Peak RH": "最大相対湿度",
    "Not loaded": "未読み込み",
    "Rotate": "回転",
    "lots": "ロット",
    "firm orders at risk": "リスクのある確定注文",
    "impacted inbound lines": "影響を受ける入荷明細",
    "suppliers": "サプライヤー",
    "SCO issues": "SCO の問題",
    "No cycle": "サイクルなし",
    "Refresh live brief": "概要を更新",
    "Priority queue": "優先キュー",
    "live signals": "リアルタイム信号",
    "Unavailable · SCO disconnected": "利用不可 · SCO 切断",
    "Context": "コンテキスト"
  },
  "sr-Latn": {
    "Humidity risk": "Rizik od vlage",
    "Inbound value at risk": "Ugrožena vrednost prijema",
    "Late inbound lines": "Zakasnele stavke prijema",
    "Peak RH": "Maks. RV",
    "Not loaded": "Nije učitano",
    "Rotate": "Rotiraj",
    "lots": "serije",
    "firm orders at risk": "ugrožene potvrđene porudžbine",
    "impacted inbound lines": "pogođene stavke prijema",
    "suppliers": "dobavljači",
    "SCO issues": "SCO problemi",
    "No cycle": "Bez ciklusa",
    "Refresh live brief": "Osveži pregled",
    "Priority queue": "Red prioriteta",
    "live signals": "signali uživo",
    "Unavailable · SCO disconnected": "Nedostupno · SCO nije povezan",
    "Context": "Kontekst"
  },
  "sr-Cyrl": {
    "Humidity risk": "Ризик од влаге",
    "Inbound value at risk": "Угрожена вредност пријема",
    "Late inbound lines": "Закаснеле ставке пријема",
    "Peak RH": "Макс. РВ",
    "Not loaded": "Није учитано",
    "Rotate": "Ротирај",
    "lots": "серије",
    "firm orders at risk": "угрожене потврђене поруџбине",
    "impacted inbound lines": "погођене ставке пријема",
    "suppliers": "добављачи",
    "SCO issues": "SCO проблеми",
    "No cycle": "Без циклуса",
    "Refresh live brief": "Освежи преглед",
    "Priority queue": "Ред приоритета",
    "live signals": "сигнали уживо",
    "Unavailable · SCO disconnected": "Недоступно · SCO није повезан",
    "Context": "Контекст"
  },
  "bg": {
    "Humidity risk": "Риск от влажност",
    "Inbound value at risk": "Застрашена входяща стойност",
    "Late inbound lines": "Закъснели входящи редове",
    "Peak RH": "Макс. ОВ",
    "Not loaded": "Не е заредено",
    "Rotate": "Завъртане",
    "lots": "партиди",
    "firm orders at risk": "застрашени потвърдени поръчки",
    "impacted inbound lines": "засегнати входящи редове",
    "suppliers": "доставчици",
    "SCO issues": "проблеми в SCO",
    "No cycle": "Няма цикъл",
    "Refresh live brief": "Обнови обзора",
    "Priority queue": "Приоритетна опашка",
    "live signals": "сигнали на живо",
    "Unavailable · SCO disconnected": "Недостъпно · SCO е изключен",
    "Context": "Контекст"
  },
  "de": {
    "Humidity risk": "Feuchterisiko",
    "Inbound value at risk": "Gefährdeter Eingangswert",
    "Late inbound lines": "Verspätete Eingangspositionen",
    "Peak RH": "Max. rel. Feuchte",
    "Not loaded": "Nicht geladen",
    "Rotate": "Drehen",
    "lots": "Chargen",
    "firm orders at risk": "gefährdete Festaufträge",
    "impacted inbound lines": "betroffene Eingangspositionen",
    "suppliers": "Lieferanten",
    "SCO issues": "SCO-Meldungen",
    "No cycle": "Kein Zyklus",
    "Refresh live brief": "Übersicht aktualisieren",
    "Priority queue": "Prioritätenliste",
    "live signals": "Live-Signale",
    "Unavailable · SCO disconnected": "Nicht verfügbar · SCO getrennt",
    "Context": "Kontext"
  },
  "ar": {
    "Humidity risk": "خطر الرطوبة",
    "Inbound value at risk": "قيمة الواردات المعرضة للخطر",
    "Late inbound lines": "بنود واردة متأخرة",
    "Peak RH": "ذروة الرطوبة النسبية",
    "Not loaded": "غير محمّل",
    "Rotate": "تدوير",
    "lots": "دفعات",
    "firm orders at risk": "طلبات مؤكدة معرضة للخطر",
    "impacted inbound lines": "بنود واردة متأثرة",
    "suppliers": "مورّدون",
    "SCO issues": "مشكلات SCO",
    "No cycle": "لا توجد دورة",
    "Refresh live brief": "تحديث الموجز",
    "Priority queue": "قائمة الأولويات",
    "live signals": "إشارات مباشرة",
    "Unavailable · SCO disconnected": "غير متاح · انقطع اتصال SCO",
    "Context": "السياق"
  }
};
  for (const [id, labels] of Object.entries(materials)) Object.assign(dictionaries[id], labels);
  const supported={"en-US":"English","es":"Espa\u00f1ol","pt-BR":"Portugu\u00eas","fr":"Fran\u00e7ais","zh-CN":"\u7b80\u4f53\u4e2d\u6587","ja":"\u65e5\u672c\u8a9e","sr-Latn":"Srpski (latinica)","sr-Cyrl":"\u0421\u0440\u043f\u0441\u043a\u0438 (\u045b\u0438\u0440\u0438\u043b\u0438\u0446\u0430)","bg":"\u0411\u044a\u043b\u0433\u0430\u0440\u0441\u043a\u0438","de":"Deutsch","ar":"\u0627\u0644\u0639\u0631\u0628\u064a\u0629"};
  const root=document.documentElement, storageKey="northstar-local-locale-v1";
  const allowed=Object.keys(supported);
  function resolve(tags){
    for(const raw of tags){
      if(!raw)continue;
      let tag;try{tag=new Intl.Locale(raw);}catch(_){continue;}
      const exact=allowed.find(k=>k.toLowerCase()===tag.toString().toLowerCase());
      if(exact)return exact;
      if(tag.language==="sr")return tag.script==="Latn"?"sr-Latn":"sr-Cyrl";
      if(tag.language==="zh")return "zh-CN";
      const found=allowed.find(k=>new Intl.Locale(k).language===tag.language);
      if(found)return found;
    }
    return "en-US";
  }
  let preference="";try{preference=localStorage.getItem(storageKey)||"";}catch(_){}
  let locale=resolve([new URLSearchParams(location.search).get("lang"),preference,...navigator.languages]);
  const t=(key,values={})=>{
    const template=dictionaries[locale]&&Object.hasOwn(dictionaries[locale],key)?dictionaries[locale][key]:key;
    return template.replace(/\{([a-z]+)\}/g,(whole,name)=>Object.hasOwn(values,name)?String(values[name]):whole);
  };
  const translateText=(value)=>value.replace(/^(\s*)(.*?)(\s*)$/su,(_,a,k,b)=>a+t(k)+b);
  const bindings=[];
  const walker=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);
  while(walker.nextNode()){
    const node=walker.currentNode;
    if(node.parentElement?.closest("script,style,[data-source-value]"))continue;
    const key=node.nodeValue.trim();
    if(key&&Object.hasOwn(dictionaries.es,key))bindings.push({node,original:node.nodeValue});
  }
  for(const node of document.querySelectorAll("[aria-label],[title],[placeholder],[alt]")){
    for(const attr of ["aria-label","title","placeholder","alt"]){
      const original=node.getAttribute(attr);
      if(original&&Object.hasOwn(dictionaries.es,original.trim()))bindings.push({node,attr,original});
    }
  }
  const control=document.getElementById("locale-choice");
  for(const [id,label] of Object.entries(supported)){
    const opt=document.createElement("option");opt.value=id;opt.textContent=label;opt.lang=id;control.append(opt);
  }
  function apply(){
    root.lang=locale;root.dir=locale==="ar"?"rtl":"ltr";document.title="Northstar | "+t("Supply Chain Intelligence");
    control.value=locale;
    document.getElementById("locale-label").textContent=t("Language");
    control.setAttribute("aria-label",t("Language"));
    for(const b of bindings){
      if(!b.node.isConnected)continue;
      const value=translateText(b.original);
      if(b.attr)b.node.setAttribute(b.attr,value);else b.node.nodeValue=value;
    }
    document.getElementById("locale-note").hidden=locale==="en-US";document.getElementById("locale-note").lang=locale;document.getElementById("locale-note").dir=root.dir;
  }
  const fmt={
    number:(n,options={})=>n==null?t("Unavailable"):new Intl.NumberFormat(locale,options).format(n),
    percent:(n,options={})=>n==null?t("Unavailable"):new Intl.NumberFormat(locale,{style:"percent",maximumFractionDigits:2,...options}).format(n),
    currency:(n,currency)=>n==null?t("Unavailable"):new Intl.NumberFormat(locale,{style:"currency",currency}).format(n),
    date:(iso,timeZone="UTC")=>iso==null?t("Unavailable"):new Intl.DateTimeFormat(locale,{dateStyle:"long",timeZone}).format(new Date(iso))
  };
  function setLocale(tag){
    locale=resolve([tag]);try{localStorage.setItem(storageKey,locale);}catch(_){}
    // A manual choice supersedes an earlier shareable language query.
    if(new URLSearchParams(location.search).has("lang")){
      const url=new URL(location.href);url.searchParams.set("lang",locale);
      try{history.replaceState(null,"",url.href);}catch(_){}
    }
    apply();window.dispatchEvent(new CustomEvent("northstar:locale",{detail:{locale}}));
    return locale;
  }
  control.addEventListener("change",()=>setLocale(control.value));
  window.NorthstarI18n={t,fmt,resolve,setLocale,getLocale:()=>locale,supported:allowed,coverage:()=>({translatedKeys:Object.keys(dictionaries[locale]||dictionaries.es).length,staticBindings:bindings.length})};
  apply();
})();
