/* Kultakantiset / KLONE: escape all untrusted metadata via textContent. */
"use strict";
const $=id=>document.getElementById(id);
const write=(node,tag,text,klass)=>{
  const el=document.createElement(tag);el.textContent=String(text ?? "");
  if(klass)el.className=klass;node.appendChild(el);return el;
};
const clear=id=>$(id).replaceChildren();
const fmt=n=>new Intl.NumberFormat("fi-FI").format(Number(n)||0);
async function get(path){
  const res=await fetch(path,{credentials:"same-origin",cache:"no-store"});
  const data=await res.json();
  if(!res.ok)throw Error(data.detail||"Paikallinen tietokantahaku epäonnistui");
  return data;
}
function sourceLink(host,url,label="Avaa lähde ja digitaalinen viite"){
  try{
    const parsed=new URL(url);
    if(parsed.protocol!=="https:"||!parsed.hostname||parsed.username||parsed.password)
      throw Error("unsafe source link");
    const a=write(host,"a",label);
    a.href=parsed.href;a.target="_blank";a.rel="noopener noreferrer";
  }catch{write(host,"span","Ei ulkoista lähdeosoitetta","muted");}
}
function displayBook(book, target=$("books"), addToFilter=true){
  const card=write(target,"article","","book");
  write(card,"small","KULTAKANTINEN · "+book.kind+" · "+(book.publication_year||"vuosi avoin"));
  write(card,"h3",book.title);
  write(card,"div",book.author,"muted");
  write(card,"p",book.owner_context);
  const tags=write(card,"div","");
  for(const motif of book.motifs)write(tags,"span",motif,"chip");
  const extra=write(card,"details","");
  write(extra,"summary","Alkuperä, saatavuus ja oikeudet");
  write(extra,"p",book.rights_note,"muted");
  write(extra,"p","Saatavuustila: "+book.digital_access,"muted");
  sourceLink(card,book.original_url);
  if(addToFilter){
    const option=document.createElement("option");
    option.value=book.entry_id;option.textContent=book.title;
    $("work").appendChild(option);
  }
}
async function loadResearch(){
  clear("researchQuestions");
  const params=new URLSearchParams({limit:"40"});
  if($("work").value)params.set("entry_id",$("work").value);
  try{
    const packet=await get("/api/golden-library/research?"+params.toString());
    const partial=packet.partial_catalog_scan?" · osa teoksista odottaa vielä tarkastelua":"";
    $("researchStatus").textContent=fmt(packet.research_questions.length)+" ehdotusta"+partial;
    $("questionCount").textContent=fmt(packet.total_candidates_before_limit);
    for(const entry of packet.research_questions){
      const section=write($("researchQuestions"),"article","","question");
      write(section,"div",entry.work_title+" · "+entry.shared_curator_theme,"tag");
      write(section,"strong",entry.research_question_fi);
      write(section,"p","Vertailuala: "+entry.discipline,"muted");
      write(section,"p","Narco Goatia -käsitetunnus: "+entry.related_narco_entry_id,"muted");
      if(entry.narco_indexed_locally){
        write(section,"p","Paikallisesta Narco Goatiasta: "+entry.narco_title_fi+
          " · näyttöluokka: "+entry.narco_evidence_status,"muted");
        for(const ref of (entry.narco_public_source_refs||[]).slice(0,2)){
          sourceLink(section,ref.source_url);
        }
      }else{
        write(section,"p","Tätä käsitettä ei ole vielä varmennettu paikallisesta Narco Goatia -indeksistä.","muted");
      }
      write(section,"small","Alustava tutkimuskysymys · ei väitteen tai lähdesisällön vahvistus","muted");
    }
    if(!packet.research_questions.length)write($("researchQuestions"),"p","Tälle teokselle ei vielä ole kuratoituja tutkimussiltoja.","muted");
  }catch(err){$("researchStatus").textContent="Tutkimussillat: "+err.message;}
}
async function loadSearch(){
  clear("searchResults");
  try{
    const params=new URLSearchParams({q:$("searchQuery").value.trim(),limit:"50"});
    const found=await get("/api/golden-library/search?"+params.toString());
    $("searchStatus").textContent=fmt(found.entries.length)+" osumaa (ainoastaan valittujen teosten metadata).";
    for(const entry of found.entries){
      displayBook(entry,$("searchResults"),false);
    }
  }catch(err){
    $("searchStatus").textContent="Haku epäonnistui: "+err.message;
  }
}
async function loadOverview(){
  $("overviewFigures").replaceChildren();
  try{
    const packet=await get("/api/golden-library/overview");
    const figures=[
      [packet.owner_selected_gold_works,"Kultakantiset (omistajan valinnat)"],
      [packet.knowledge_atlas.distinct_articles,"Knowledge Atlas (Wikipedia-artikkelit)"],
      [packet.narco_goatia.distinct_concepts,"Narco Goatia (indeksimerkinnät)"]
    ];
    for(const [number,label] of figures){
      const box=write($("overviewFigures"),"div","","stat");
      write(box,"strong",fmt(number));
      write(box,"small",label);
    }
    const parts=[];
    if(!packet.knowledge_atlas.installed)parts.push("Knowledge Atlas vielä alustamatta");
    if(!packet.narco_goatia.installed)parts.push("Narco Goatia vielä alustamatta");
    if(packet.knowledge_atlas.installed){
      parts.push("Knowledge Atlas: "+Object.entries(packet.knowledge_atlas.languages)
        .map(([language,count])=>language+" "+fmt(count)).join(", "));
      parts.push("tavoite "+fmt(packet.knowledge_atlas.target_articles)+" eri artikkelia, ei vielä väite saavuttamisesta");
    }
    if(packet.narco_goatia.installed){
      parts.push("PsychonautWiki-tunnisteisiin liitettyjä indeksimerkintöjä "+
        fmt(packet.narco_goatia.psychonautwiki_indexed_entries));
    }
    parts.push("ei ulkoisia tiedonkeruita eikä mallikutsuja");
    $("overviewStatus").textContent=parts.join(" · ");
  }catch(err){
    $("overviewStatus").textContent="Tietopankkien yhteenvedon haku epäonnistui: "+err.message;
  }
}
async function loadAtlas(){
  clear("atlasResults");
  const params=new URLSearchParams({limit:"40"});
  if($("work").value)params.set("entry_id",$("work").value);
  if($("atlasLanguage").value)params.set("language",$("atlasLanguage").value);
  try{
    const packet=await get("/api/golden-library/atlas?"+params.toString());
    $("atlasCount").textContent=fmt(packet.matched_count);
    if(!packet.installed){
      $("atlasStatus").textContent="Knowledge Atlas -tietokantaa ei ole vielä alustettu tällä laitteella. Yhtään artikkelia ei ole ladattu tämän näkymän kautta.";
      return;
    }
    const parts=[fmt(packet.matched_count)+" todellista revision osumaa"];
    if(packet.hints_with_no_matching_indexed_page){
      parts.push(fmt(packet.hints_with_no_matching_indexed_page)+" valittua aiheviitettä ei vielä indeksissä");
    }
    if(packet.partial_catalog_scan)parts.push("tarkasteltu vain osa Kultakantisista");
    if(packet.truncated_results)parts.push("näytetään vain osa osumista");
    $("atlasStatus").textContent=parts.join(" · ");
    for(const link of packet.matched_links){
      const section=write($("atlasResults"),"article","","atlas-link");
      write(section,"div",link.work_title+" · "+link.curated_theme,"eyebrow");
      write(section,"h3",link.article.title+" ("+link.article.language+")");
      write(section,"p","Wikipedia ID "+link.article.page_id+
        " · revisio "+link.article.revision_id+
        " · "+link.article.revision_at,"muted");
      write(section,"p","Lisenssi: "+link.article.license_name+
        (link.article.stored_article_truncated?" · paikallinen teksti osittainen":""),"muted");
      sourceLink(section,link.article.revision_url,"Avaa artikkelin täsmällinen versio");
      sourceLink(section,link.article.attribution_url,"Avaa artikkelin muokkaushistoria");
      write(section,"p","Kuratoitu ehdotettu yhteys, ei sisällöllisen tai tieteellisen väitteen vahvistus.","muted");
    }
    if(!packet.matched_links.length)write($("atlasResults"),"p",
      "Valituilla motiiveilla ei löytynyt vielä vastaavia tallennettuja Wikipedia-revisioita.","muted");
  }catch(err){
    $("atlasStatus").textContent="Knowledge Atlas -yhteys: "+err.message;
  }
}
$("atlasForm").addEventListener("submit",evt=>{evt.preventDefault();loadAtlas();});
async function runHealth(){
  $("healthStatus").textContent="Tarkistetaan paikallisen kirjastotiedoston eheyttä…";
  try{
    const result=await get("/api/golden-library/health");
    $("healthStatus").textContent=
      (result.sqlite_quick_check_ok?"SQLite-rakenne kunnossa":"SQLite-tarkistus ilmoitti virheen")+
      " · "+fmt(result.selected_works)+" Kultakantista"+
      " · "+fmt(result.selection_and_revision_audit_events)+" auditointitapahtumaa"+
      " · tieteellisiä väitteitä ei vahvistettu";
  }catch(err){
    $("healthStatus").textContent="Paikallinen tarkistus epäonnistui: "+err.message;
  }
}
$("healthButton").addEventListener("click",runHealth);
$("searchForm").addEventListener("submit",evt=>{evt.preventDefault();loadSearch();});
$("filterForm").addEventListener("submit",evt=>{evt.preventDefault();loadResearch();loadAtlas();});
async function initialize(){
  try{
    const [status,catalog,edges]=await Promise.all([
      get("/api/golden-library/status"),
      get("/api/golden-library/catalog?limit=300"),
      get("/api/golden-library/connections?limit=100"),
    ]);
    if(!status.installed){
      $("status").textContent="Kultakantisen tietokantaa ei ole alustettu. Käytä Termuxissa klone-golden-library-phone.sh -skriptiä.";
      return;
    }
    $("goldCount").textContent=fmt(status.gold_selected_works);
    $("edgeCount").textContent=fmt(edges.connections.length);
    $("status").textContent="Valinnat luetaan puhelimen paikallisesta SQLite-tietokannasta. Ulkoisia GPT-kutsuja: 0.";
    for(const book of catalog.entries)displayBook(book);
    if(status.gold_selected_works>catalog.entries.length){
      write($("books"),"p","Kirjastossa on lisää teoksia; tämä näkymä näyttää korkeintaan 300 vanhinta.","muted");
    }
    for(const link of edges.connections){
      const block=write($("connections"),"article","","edge");
      write(block,"strong",link.left+" × "+link.right);
      write(block,"p",link.shared_curated_motifs.join(" · "));
      write(block,"span","Ehdotettu motiiviyhteys, ei diagnoosi","muted");
    }
    if(edges.partial_scan){
      write($("connections"),"p","Vertailu on rajattu turvallisesti ensimmäisiin "+fmt(edges.scanned_work_count)+" teokseen.","muted");
    }
    if(edges.truncated_results){
      write($("connections"),"p","Näytetään vain osa yhteyksistä.","muted");
    }
    if(!edges.connections.length){
      write($("connections"),"p","Yhteisiä kuratoituja motiiveja ei löytynyt vielä.","muted");
    }
    await Promise.all([loadResearch(),loadAtlas(),loadOverview()]);
  }catch(err){$("status").textContent="Kirjastoa ei saatu avattua: "+err.message;}
}
initialize();
