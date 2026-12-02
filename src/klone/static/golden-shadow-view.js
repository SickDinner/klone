/* Golden Shadow: untrusted metadata is text-only. Local read-only GETs. */
"use strict";
const $=id=>document.getElementById(id);
const put=(target,tag,text,klass)=>{
  const el=document.createElement(tag);el.textContent=String(text ?? "");
  if(klass)el.className=klass;target.appendChild(el);return el;
};
const clear=id=>$(id).replaceChildren();
const fmt=n=>new Intl.NumberFormat("fi-FI").format(Number(n)||0);
async function get(path){
  const r=await fetch(path,{credentials:"same-origin",cache:"no-store"});
  const data=await r.json();
  if(!r.ok)throw Error(data.detail||"Paikallinen haku epäonnistui");
  return data;
}
function outbound(parent,url,label){
  try{
    const parsed=new URL(url);
    if(parsed.protocol!=="https:"||!parsed.hostname||parsed.username||parsed.password)
      throw Error("unsafe external URL");
    const a=put(parent,"a",label);a.href=parsed.href;
    a.rel="noopener noreferrer";a.target="_blank";
  }catch{put(parent,"span","Alkuperäinen lähde puuttuu","muted");}
}
function displayBook(book){
  const card=document.createElement("article");card.className="book";
  put(card,"div","KULTAKANTINEN · "+book.kind+" · "+book.publication_year,"eyebrow");
  put(card,"h3",book.title);
  put(card,"div",book.author,"muted");
  put(card,"p",book.owner_context);
  put(card,"div","Teemat: "+book.motifs.join(" · "),"muted");
  const rights=document.createElement("details");
  const summary=put(rights,"summary","Digitaalisen aineiston käyttöoikeudet");
  put(rights,"p",book.rights_note,"muted");
  card.appendChild(rights);
  outbound(card,book.original_url,"Avaa virallinen digitaalinen viite");
  $("books").appendChild(card);
}
async function loadBooks(){
  try{
    const [status,catalog,graph]=await Promise.all([
      get("/api/golden-shadow/status"),
      get("/api/golden-shadow/library/catalog"),
      get("/api/golden-shadow/library/connections")
    ]);
    const stats=$("goldStats");
    const st=put(stats,"div","","stat");
    put(st,"strong",fmt(status.golden.gold_selected_works));
    put(st,"span","Kultakantista","muted");
    for(const entry of catalog.entries)displayBook(entry);
    if(!graph.connections.length){
      put($("connections"),"p","Kirjaston yhdysverkolle ei vielä löytynyt yhteisiä kuratoituja teemoja.","muted");
    }
    for(const conn of graph.connections){
      const item=put($("connections"),"div","","list");
      put(item,"strong",conn.left+" × "+conn.right);
      put(item,"p",conn.shared_curated_motifs.join(", "),"muted");
      put(item,"div","Tulkinnallinen ehdotus, ei tieteellinen havainto.","muted");
    }
  }catch(e){put($("books"),"p","Kultakantisen tietokanta alustamatta: "+e.message,"muted");}
}
let currentTick=0;
async function loadCast(){
  try{
    const response=await get("/api/golden-shadow/shadow/cast");
    const hosts={noki:"Korpin torni",aapiskukko:"Aapissali",pollo:"Pöllön ullakko",kipina:"Satulaboratorio"};
    for(const character of response.characters){
      const avatar=put($("avatars"),"div","","avatar");
      put(avatar,"span",character.symbol,"sprite");
      put(avatar,"strong",character.name);
      put(avatar,"span",hosts[character.id]||character.home,"room");
    }
  }catch(e){put($("avatars"),"p",e.message,"muted");}
}
async function showScene(){
  clear("dialogue");
  const event=$("sceneKind").value;
  const topic=$("topic").value.trim();
  try{
    const params=new URLSearchParams({event,tick:String(currentTick++),topic});
    const result=await get("/api/golden-shadow/shadow/scene?"+params);
    $("sceneInfo").textContent=
      result.public_event_summary+" · "+result.virtual_mood+
      " · neljä alkuperäistä fiktiivistä hahmoa · 0 GPT-kutsua";
    for(const msg of result.group_dialogue){
      const block=put($("dialogue"),"div","","talk");
      put(block,"strong",msg.speaker_name);
      put(block,"p",msg.utterance);
    }
  }catch(e){$("sceneInfo").textContent=e.message;}
}
$("sceneForm").addEventListener("submit",e=>{e.preventDefault();showScene();});
Promise.all([loadBooks(),loadCast()]).then(showScene);
