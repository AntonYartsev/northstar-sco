(() => {
  "use strict";
  const dictionaries=window.NORTHSTAR_LOCALES;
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
