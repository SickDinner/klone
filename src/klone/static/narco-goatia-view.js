/* Narco Goatia: all source text is untrusted. No HTML injection or browsing from UI. */
"use strict";
const $ = id => document.getElementById(id);
const fmt = n => new Intl.NumberFormat("fi-FI").format(Number(n) || 0);
const write = (node, tag, value, css="") => {
  const x = document.createElement(tag);x.textContent = String(value || "");
  if(css)x.className=css;node.appendChild(x);return x;
};
async function localGet(path){
  const res=await fetch(path,{credentials:"same-origin",cache:"no-store"});
  const data=await res.json();
  if(!res.ok)throw new Error(String(data.detail||"Paikallinen tiedonhaku epäonnistui"));
  return data;
}
function safeExternal(url){
  try{
    const u=new URL(url);
    const valid=["psychonautwiki.org","m.psychonautwiki.org",
      "en.psychonautwiki.org","www.erowid.org","erowid.org",
      "press.princeton.edu","pubmed.ncbi.nlm.nih.gov","pmc.ncbi.nlm.nih.gov",
      "doi.org","www.bmj.com","academic.oup.com","github.com",
      "fi.wikipedia.org","en.wikipedia.org","sv.wikipedia.org"];
    return u.protocol==="https:"&&valid.includes(u.hostname)?u.href:null;
  }catch{return null;}
}
function link(box,href,label){
  const target=safeExternal(href);
  if(!target){write(box,"span",label,"small");return;}
  const a=write(box,"a",label);a.href=target;a.target="_blank";
  a.rel="noopener noreferrer";
}
function entryCard(parent,e,showSummary=true){
  const card=document.createElement("article");card.className="card";
  write(card,"div",e.kind+" · "+e.evidence_status+" · "+e.translation_state,"tags");
  write(card,"h3",e.title_fi || e.title_original);
  if(e.title_original!==e.title_fi)write(card,"div","Alkuperäinen nimike: "+e.title_original,"small");
  if(showSummary){
    write(card,"p",e.summary_fi || "Alkuperäinen nimike on luetteloitu; suomenkielinen sisältö odottaa lähteiden tarkistusta.");
  }
  if(e.domain)write(card,"div","Aihealue: "+e.domain,"small");
  const links=document.createElement("div");links.className="source-links";
  for(const src of (e.sources||[]).slice(0,6)){
    link(links,src.source_url,src.source_id+" · lähde");
  }
  card.appendChild(links);
  parent.appendChild(card);
}
async function initialize(){
  try{
    const [status, sources]=await Promise.all([
      localGet("/api/narco-goatia/status"),
      localGet("/api/narco-goatia/sources")
    ]);
    $("entryCount").textContent=fmt(status.distinct_entries);
    $("substCount").textContent=fmt(status.entry_counts?.substanssi);
    $("jungCount").textContent=fmt(status.entry_counts?.jung_kasite);
    $("pendingCount").textContent=fmt(status.translation_pending);
    if(!status.installed){
      $("searchStatus").textContent="Tietokantaa ei ole alustettu. Käytä Termuxissa narco-goatia-skriptiä.";
    }else{
      $("searchStatus").textContent="Paikallinen hakemisto valmis. Luokitukset eivät ole varmennettuja kliinisiä tosiasioita.";
      const [jung,studies]=await Promise.all([
        localGet("/api/narco-goatia/jung"),
        localGet("/api/narco-goatia/catalog?kind=tutkimus&limit=30")
      ]);
      for(const row of jung.entries)entryCard($("jungItems"),row,true);
      for(const row of studies.entries)entryCard($("researchItems"),row,true);
    }
    for(const src of sources.sources){
      const section=document.createElement("article");section.className="card";
      write(section,"h3",src.name);
      link(section,src.url,"Avaa alkuperäinen lähde");
      write(section,"p","Käyttöoikeus: "+src.rights+" · "+src.reuse,"small");
      $("sourceItems").appendChild(section);
    }
  }catch(err){
    $("searchStatus").textContent="Alustus: "+err.message;
  }
}
$("searchForm").addEventListener("submit",async e=>{
  e.preventDefault();$("results").replaceChildren();
  $("searchButton").disabled=true;
  $("searchStatus").textContent="Haetaan tietokannasta…";
  try{
    const params=new URLSearchParams({q:$("query").value.trim(),limit:"30"});
    if($("kind").value)params.set("kind",$("kind").value);
    const answer=await localGet("/api/narco-goatia/search?"+params.toString());
    $("searchStatus").textContent=fmt(answer.results.length)+" osumaa. Tieto on lähdekohtaisesti arvioitavaa.";
    for(const row of answer.results)entryCard($("results"),row);
  }catch(err){$("searchStatus").textContent=err.message;}
  finally{$("searchButton").disabled=false;}
});
$("councilForm").addEventListener("submit",async e=>{
  e.preventDefault();$("councilResults").replaceChildren();
  $("councilStatus").textContent="Kootaan rajattua julkista lähdepakettia…";
  try{
    const p=new URLSearchParams({q:$("councilQuestion").value.trim()});
    const result=await localGet(
      "/api/narco-goatia/council/"+encodeURIComponent($("ring").value)+"?"+p
    );
    $("councilStatus").textContent=
      result.members.length+" jäsentä · "+result.source_records_unverified.length+
      " lähdetietuetta · 0 GPT-kutsua · Ei muistikirjoituksia";
    write($("councilResults"),"h3","Roolikohtaiset tutkimuslinssit");
    write($("councilResults"),"p",result.disciplinary_lenses.join(" · "));
    for(const item of result.source_records_unverified){
      const article=document.createElement("article");article.className="card";
      write(article,"h3",item.title_fi);
      write(article,"p",item.summary_fi_unverified||"Lähdeluettelo, ei vielä suomenkielistä tiivistelmää.");
      for(const ref of item.source_refs)link(article,ref.url,ref.source+" · "+ref.copyright_permission);
      $("councilResults").appendChild(article);
    }
  }catch(err){$("councilStatus").textContent=err.message;}
});
initialize();
