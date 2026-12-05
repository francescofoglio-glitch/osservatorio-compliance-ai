(function(){
  "use strict";
  var CAT = {regolazione:"Regolazione", privacy:"Privacy e protezione dei dati", giurisprudenza:"Giurisprudenza e provvedimenti", lavoro:"Lavoro e HR", etica:"Etica e governance", sicurezza:"Sicurezza e incidenti", imprese:"Impatto sulle imprese", standard:"Standard e certificazioni"};
  var TIPO = {ufficiale:"Fonte ufficiale", ricerca:"Ricerca", commento:"Commento", stampa:"Stampa"};
  var GIU = ["UE","Italia","USA","Regno Unito","Internazionale"];
  var IMPLAB = ["","Marginale","Da monitorare","Rilevante","Alto","Critico"];
  var CRIT = [["giuridico","Effetto giuridico",.30],["soggetti","Soggetti coinvolti",.25],["urgenza","Urgenza o scadenze",.20],["fonte","Autorevolezza della fonte",.15],["novita","Novità",.10]];
  var CRITDESC = ["nessuno","limitato","significativo","forte"];
  var H = 3600000;
  var PAGINA = 200, PASSO = 100;
  var DATA_URL = "data/latest.json";

  var NEWS = [], byId = {}, generato = null, prova = false;
  var shown = PAGINA, lastKey = "";

  function prep(n){ n.t = Date.parse(n.pubblicata); n.imp = n.impatto.livello; byId[n.id] = n; }
  function ore(n){ return (Date.now() - n.t) / H; }

  function st(k,v){ try{ if(v===undefined){ var r=localStorage.getItem(k); return r?JSON.parse(r):null; } if(v===null) localStorage.removeItem(k); else localStorage.setItem(k,JSON.stringify(v)); }catch(e){ return null; } }
  var S = {cat:[],giu:[],tipo:[],per:"0",q:"",ver:false,sal:false,imp:0,ord:"data"};
  var saved = st("oca-saved")||[]; var lastVisit = st("oca-visit"); var ricorda = !!st("oca-ric"); var nuove = !!st("oca-nuove");
  var fresh = {}; var root = document.documentElement;
  function $(id){ return document.getElementById(id); }
  function esc(s){ return String(s).replace(/[&<>"']/g,function(c){return {"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c];}); }
  function safeUrl(u){ return /^https?:\/\//i.test(u) ? u : "#"; }

  function counts(){
    var c={cat:{},giu:{},tipo:{}};
    NEWS.forEach(function(n){ c.cat[n.categoria]=(c.cat[n.categoria]||0)+1; c.tipo[n.tipo]=(c.tipo[n.tipo]||0)+1; n.giurisdizioni.forEach(function(g){ c.giu[g]=(c.giu[g]||0)+1; }); });
    return c;
  }
  function buildSide(){
    var C = counts();
    $("fCat").innerHTML = Object.keys(CAT).map(function(k){ return '<li><button type="button" data-k="cat" data-v="'+k+'" aria-pressed="false"><span>'+CAT[k]+'</span><span class="n">'+(C.cat[k]||0)+'</span></button></li>'; }).join("");
    $("fGiu").innerHTML = GIU.map(function(g){ return '<button type="button" class="chip" data-k="giu" data-v="'+g+'" aria-pressed="false">'+g+'<small>'+(C.giu[g]||0)+'</small></button>'; }).join("");
    $("fTipo").innerHTML = Object.keys(TIPO).map(function(k){ return '<button type="button" class="chip" data-k="tipo" data-v="'+k+'" aria-pressed="false">'+TIPO[k]+'<small>'+(C.tipo[k]||0)+'</small></button>'; }).join("");
    $("fImp").innerHTML = [[0,"Tutti"],[3,"3 o più"],[4,"4 o più"],[5,"Critico"]].map(function(p){ return '<button type="button" class="chip" data-imp="'+p[0]+'" aria-pressed="false">'+p[1]+'</button>'; }).join("");
  }

  var fmtD = new Intl.DateTimeFormat("it-IT",{day:"numeric",month:"short"});
  var fmtL = new Intl.DateTimeFormat("it-IT",{weekday:"long",day:"numeric",month:"long"});
  var fmtH = new Intl.DateTimeFormat("it-IT",{hour:"2-digit",minute:"2-digit"});
  var mesiDelleFonti = {
    january:"gennaio", february:"febbraio", march:"marzo", april:"aprile",
    may:"maggio", june:"giugno", july:"luglio", august:"agosto",
    september:"settembre", october:"ottobre", november:"novembre", december:"dicembre"
  };
  function dataItaliana(testo){
    // L’archivio conserva la data originale. La scheda mostra i mesi in italiano.
    return testo.replace(/\b(\d{1,2})\s+([a-z]+)\s+(\d{4})\b/gi, function(data, giorno, mese, anno){
      var nome = mesiDelleFonti[mese.toLowerCase()];
      return typeof nome === "string" ? giorno+" "+nome+" "+anno : data;
    });
  }
  function dayKey(t){ var d=new Date(t); return d.getFullYear()+"-"+d.getMonth()+"-"+d.getDate(); }

  function match(n){
    if(S.cat.length && S.cat.indexOf(n.categoria)<0) return false;
    if(S.tipo.length && S.tipo.indexOf(n.tipo)<0) return false;
    if(S.giu.length && !n.giurisdizioni.some(function(g){return S.giu.indexOf(g)>=0;})) return false;
    if(S.imp && n.imp < S.imp) return false;
    if(S.per!=="0" && ore(n) > parseInt(S.per,10)*24) return false;
    if(S.ver && n.stato!=="verificata") return false;
    if(S.sal && saved.indexOf(n.id)<0) return false;
    if(S.q){ var hay=(n.titolo+" "+n.sintesi+" "+n.perche_conta+" "+n.fonti.map(function(f){return f.nome;}).join(" ")).toLowerCase(); if(hay.indexOf(S.q.toLowerCase())<0) return false; }
    return true;
  }
  var TIPTXT = "Stima automatica, da 1 a 5, di quanto conta per chi lavora in compliance. Non è un parere legale.";
  $("tipSideTxt").textContent = TIPTXT;
  function meter(n){
    var b=""; for(var i=1;i<=5;i++) b+='<i'+(i<=n.imp?' class="on"':'')+'></i>';
    return '<span class="impwrap l'+n.imp+'"><button type="button" class="imp" data-tip aria-describedby="tip-'+n.id+'" aria-label="Impatto '+IMPLAB[n.imp].toLowerCase()+', '+n.imp+' su 5"><span class="lab">Impatto</span><span class="bars" aria-hidden="true">'+b+'</span>'+IMPLAB[n.imp]+'</button><span class="tip" role="tooltip" id="tip-'+n.id+'"><b>Impatto '+n.imp+' su 5: '+IMPLAB[n.imp].toLowerCase()+'</b>'+TIPTXT+'</span></span>';
  }
  function impBox(n){
    var h='<div class="impbox l'+n.imp+'" id="ib-'+n.id+'" hidden><p><b>Impatto '+n.imp+' su 5, '+IMPLAB[n.imp].toLowerCase()+'.</b> '+esc(n.impatto.nota)+'</p><dl class="crit">';
    CRIT.forEach(function(k){ var v=n.impatto.criteri[k[0]], s=""; for(var i=1;i<=3;i++) s+='<i'+(i<=v?' class="on"':'')+'></i>'; h+='<dt>'+k[1]+'</dt><dd><span class="seg4" aria-hidden="true">'+s+'</span></dd><dd class="v">'+v+' su 3, '+CRITDESC[v]+' (peso '+Math.round(k[2]*100)+'%)</dd>'; });
    return h+'</dl></div>';
  }
  function card(n, hl){
    var isNew = fresh[n.id] || (nuove && lastVisit && n.t > lastVisit);
    var verificata = n.stato==="verificata";
    var corr = (n.correlate||[]).filter(function(id){ return byId[id]; });
    var h = '<article class="card'+(hl?' hl':'')+'" id="n-'+n.id+'">';
    h += '<div class="meta"><span>'+fmtD.format(n.t)+'</span><span class="tag">'+esc(CAT[n.categoria]||n.categoria)+'</span>';
    n.giurisdizioni.forEach(function(g){ h+='<span class="tag" title="Giurisdizione">'+esc(g)+'</span>'; });
    h += '<span class="tag'+(n.tipo==="ufficiale"?' src-uff':'')+'">'+esc(TIPO[n.tipo]||n.tipo)+'</span>';
    if(isNew) h += '<span class="tag new">Nuova</span>';
    h += meter(n)+'</div>';
    h += '<h3><a href="'+esc(safeUrl(n.fonti[0].url))+'" target="_blank" rel="noopener">'+esc(n.titolo)+'</a></h3>';
    h += '<p>'+esc(n.sintesi)+'</p>';
    h += '<div class="why"><b>Perché conta</b>'+esc(n.perche_conta)+'</div>';
    if(n.azione){
      h += '<div class="todo"><div><b>Indicazione dalla fonte.</b> '+esc(n.azione.testo)+'</div>';
      if(n.azione.scadenza) h += '<div><b>Termine indicato dalla fonte:</b> '+esc(dataItaliana(n.azione.scadenza))+'</div>';
      h += '</div>';
    }
    h += '<div class="foot">';
    if(verificata) h += '<span class="ver">Verificata sulla fonte</span>'; else h += '<span class="ai">Sintesi generata con AI, non ancora verificata</span>';
    h += '<span>Fonti: '+n.fonti.map(function(f){return '<a href="'+esc(safeUrl(f.url))+'" target="_blank" rel="noopener">'+esc(f.nome)+'</a>';}).join(", ")+'</span>';
    if(n.nota) h += '<span class="ai">'+esc(n.nota)+'</span>';
    h += '<button type="button" class="linkbtn" data-imp-open="'+n.id+'" aria-expanded="false">Perché questo impatto</button>';
    h += '<button type="button" class="linkbtn" data-save="'+n.id+'" aria-pressed="'+(saved.indexOf(n.id)>=0)+'">'+(saved.indexOf(n.id)>=0?'Salvata':'Salva')+'</button>';
    if(corr.length) h += '<button type="button" class="linkbtn" data-rel="'+n.id+'" aria-expanded="false">'+corr.length+(corr.length===1?' notizia correlata':' notizie correlate')+'</button>';
    h += '</div>'+impBox(n);
    if(corr.length){ h += '<div class="related" id="rel-'+n.id+'" hidden><b>Correlate</b><ul>'+corr.map(function(id){ var m=byId[id]; return '<li><a href="#n-'+m.id+'">'+esc(m.titolo)+'</a> ('+fmtD.format(m.t)+')</li>'; }).join("")+'</ul></div>'; }
    return h+'</article>';
  }
  function render(){
    var key = JSON.stringify(S); if(key!==lastKey){ lastKey=key; shown=PAGINA; }
    var list = NEWS.filter(match);
    list.sort(S.ord==="impatto" ? function(a,b){return b.imp-a.imp || b.t-a.t;} : function(a,b){return b.t-a.t;});
    var urg = list.filter(function(n){return n.evidenza && ore(n)<=48;});
    $("urgent").innerHTML = urg.length ? '<h2>Da non perdere nelle ultime 48 ore</h2>'+urg.map(function(n){return card(n,true);}).join("") : "";
    var rest = list.filter(function(n){return urg.indexOf(n)<0;});
    var visibili = rest.slice(0, shown);
    var html="", cur="";
    visibili.forEach(function(n){ if(S.ord!=="impatto"){ var k=dayKey(n.t); if(k!==cur){ cur=k; html+='<h2 class="day">'+fmtL.format(n.t)+'</h2>'; } } html+=card(n,false); });
    if(!list.length) html='<div class="empty"><b>Nessuna notizia con questi filtri</b>Prova ad allargare il periodo, abbassare l’impatto minimo o togliere un filtro.</div>';
    if(!NEWS.length && !loadError) html='<div class="empty"><b>Nessuna notizia disponibile</b>Non ci sono ancora notizie pubblicate.</div>';
    $("feed").innerHTML = html;
    var altre = rest.length - visibili.length;
    $("more").hidden = altre <= 0;
    $("bMore").textContent = "Mostra altre notizie ("+altre+")";
    $("count").textContent = "Mostrate "+list.length+" notizie su "+NEWS.length;
    $("nSal").textContent = saved.length;
    document.querySelectorAll("[data-k]").forEach(function(b){ b.setAttribute("aria-pressed", S[b.dataset.k].indexOf(b.dataset.v)>=0); });
    document.querySelectorAll("[data-imp]").forEach(function(b){ b.setAttribute("aria-pressed", String(parseInt(b.dataset.imp,10)===S.imp)); });
    if(ricorda) st("oca-filt", S);
  }
  document.addEventListener("click",function(e){
    var b=e.target.closest("button"); if(!b) return;
    if(b.dataset.k){ var arr=S[b.dataset.k], i=arr.indexOf(b.dataset.v); if(i<0) arr.push(b.dataset.v); else arr.splice(i,1); render(); }
    else if(b.dataset.imp!==undefined){ S.imp=parseInt(b.dataset.imp,10); render(); }
    else if(b.dataset.save){ var id=b.dataset.save, j=saved.indexOf(id); if(j<0) saved.push(id); else saved.splice(j,1); st("oca-saved",saved); render(); }
    else if(b.dataset.rel){ var el=$("rel-"+b.dataset.rel); el.hidden=!el.hidden; b.setAttribute("aria-expanded", String(!el.hidden)); }
    else if(b.dataset.impOpen){ var bx=$("ib-"+b.dataset.impOpen); bx.hidden=!bx.hidden; b.setAttribute("aria-expanded", String(!bx.hidden)); }
  });
  document.addEventListener("click",function(e){
    var t=e.target.closest("[data-tip]");
    document.querySelectorAll(".impwrap.show,.tipwrap.show").forEach(function(w){ if(!t || !w.contains(t)) w.classList.remove("show"); });
    if(t){ var w=t.closest(".impwrap,.tipwrap"); if(w) w.classList.toggle("show"); }
  });
  document.addEventListener("keydown",function(e){
    if(e.key==="Escape"){ document.querySelectorAll(".impwrap.show,.tipwrap.show").forEach(function(w){ w.classList.remove("show"); }); var a=document.activeElement; if(a && a.hasAttribute && a.hasAttribute("data-tip")) a.blur(); }
  });
  $("q").addEventListener("input",function(){ S.q=this.value.trim(); render(); });
  $("per").addEventListener("change",function(){ S.per=this.value; render(); });
  $("ord").addEventListener("change",function(){ S.ord=this.value; render(); });
  $("oVer").addEventListener("change",function(){ S.ver=this.checked; render(); });
  $("oSal").addEventListener("change",function(){ S.sal=this.checked; render(); });
  $("oRicorda").addEventListener("change",function(){ ricorda=this.checked; if(ricorda){ st("oca-ric",true); st("oca-filt",S); } else { st("oca-ric",null); st("oca-filt",null); } });
  $("oNuove").addEventListener("change",function(){ nuove=this.checked; if(nuove){ st("oca-nuove",true); } else { st("oca-nuove",null); st("oca-visit",null); lastVisit=null; } render(); });
  $("bReset").addEventListener("click",function(){ S={cat:[],giu:[],tipo:[],per:"0",q:"",ver:false,sal:false,imp:0,ord:"data"}; $("q").value=""; $("per").value="0"; $("ord").value="data"; $("oVer").checked=false; $("oSal").checked=false; render(); });
  $("bHow").addEventListener("click",function(){ var o=$("how").classList.toggle("open"); this.setAttribute("aria-expanded",String(o)); });
  $("bFilt").addEventListener("click",function(){ var o=$("fbody").classList.toggle("open"); this.setAttribute("aria-expanded",String(o)); });
  $("bMore").addEventListener("click",function(){ shown += PASSO; render(); });

  var loadError = false;
  function stamp(){ $("upd").textContent = generato ? "Dati aggiornati alle "+fmtH.format(new Date(generato)) : ""; }

  // Carica data/latest.json senza cache. In caso di errore di rete i dati già mostrati restano.
  function carica(aggiornamento){
    return fetch(DATA_URL, {cache:"no-cache"}).then(function(r){
      if(!r.ok) throw new Error("HTTP "+r.status);
      return r.json();
    }).then(function(d){
      if(!d || !Array.isArray(d.notizie)) throw new Error("formato non valido");
      var nuoveIds = d.notizie.filter(function(n){ return !byId[n.id]; }).map(function(n){ return n.id; });
      byId = {}; NEWS = d.notizie; NEWS.forEach(prep);
      if(aggiornamento) nuoveIds.forEach(function(id){ fresh[id]=true; });
      generato = d.generato; prova = !!d.prova; loadError = false;
      $("demo").hidden = !prova;
      buildSide(); stamp(); render();
      return aggiornamento ? nuoveIds.length : 0;
    });
  }

  $("bUpd").addEventListener("click",function(){
    var b=this; b.disabled=true; b.setAttribute("aria-busy","true"); b.textContent="Aggiornamento in corso"; $("toast").className="toast"; $("toast").textContent="";
    carica(true).then(function(n){
      $("toast").textContent = n===0 ? "Nessuna novità dall’ultimo aggiornamento." : n===1 ? "1 nuova notizia." : n+" nuove notizie.";
    }).catch(function(){
      loadError = true;
      $("toast").className="toast err";
      $("toast").textContent="Non riesco ad aggiornare: controlla la connessione e riprova. Le notizie già mostrate restano visibili.";
    }).then(function(){
      b.disabled=false; b.removeAttribute("aria-busy"); b.textContent="Aggiorna";
    });
  });

  function setTheme(t){ if(t){ root.setAttribute("data-theme",t); } $("bTheme").setAttribute("aria-pressed", String(t==="dark")); }
  var th = st("oca-theme"); if(th){ setTheme(th); } else if(window.matchMedia && matchMedia("(prefers-color-scheme: dark)").matches){ $("bTheme").setAttribute("aria-pressed","true"); }
  $("bTheme").addEventListener("click",function(){ var dark = this.getAttribute("aria-pressed")!=="true"; setTheme(dark?"dark":"light"); st("oca-theme",dark?"dark":"light"); });

  if(ricorda){ var f=st("oca-filt"); if(f){ S=f; if(S.imp===undefined) S.imp=0; if(!S.ord) S.ord="data"; $("q").value=S.q||""; $("per").value=S.per||"0"; $("ord").value=S.ord; $("oVer").checked=!!S.ver; $("oSal").checked=!!S.sal; } }
  $("oRicorda").checked=ricorda; $("oNuove").checked=nuove;
  buildSide();
  carica(false).catch(function(){
    loadError = true;
    $("feed").innerHTML='<div class="empty"><b>Non riesco a caricare le notizie</b>Controlla la connessione e usa “Aggiorna” per riprovare.</div>';
    $("count").textContent="";
  }).then(function(){ if(nuove){ st("oca-visit", Date.now()); } });
})();

(function () {
  const toggle = document.getElementById("siteMenuToggle");
  const navigation = document.getElementById("siteNavigation");
  toggle.closest("header").setAttribute("data-menu-ready", "");
  toggle.addEventListener("click", function () {
    toggle.setAttribute("aria-expanded", String(toggle.getAttribute("aria-expanded") !== "true"));
  });
  navigation.addEventListener("keydown", function (event) {
    if (event.key === "Escape" && toggle.getAttribute("aria-expanded") === "true" && toggle.offsetWidth) {
      toggle.setAttribute("aria-expanded", "false");
      toggle.focus();
    }
  });
}());
