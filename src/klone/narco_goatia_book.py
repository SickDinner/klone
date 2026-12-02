"""Narco Goatia: versionable Finnish multi-volume research-book blueprint.

This is an original TABLE OF CONTENTS, not translated copyrighted text
and not an automatically written scientific monograph. Every chapter is
initially a proposal with explicit not-yet-researched status.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from .evidence_io import write_new_report
from .narco_goatia_atlas import NarcoAtlas, _digest
from .narco_goatia_topics import VERSION, SOURCES

# Twelve volumes, eight concrete chapters each; designed for human review.
VOLUMES = (
    ("01", "Tutkimuksen perusteet ja tietoteoria", (
        "Psykonautiikka tutkimuksen ja kokemuksen rajalla",
        "Mitä tarkoitetaan tietoisuudella?",
        "Tieteen, filosofian ja kokemuskerronnan evidenssierot",
        "Lähteen alkuperä, versiointi ja tekijänoikeus",
        "Kokeellinen asetelma ja vertailukelpoisuus",
        "Laadullinen ja määrällinen fenomenologia",
        "Havaintoharhat, valikoituminen ja ennakko-odotukset",
        "Kriittinen arviointi ja toistettavat havainnot",
    )),
    ("02", "Aivot, neurokemia ja tietoisuuden mekanismit", (
        "Hermoston toiminnallinen rakenne",
        "Välittäjäaineet, reseptorit ja hermoverkostot",
        "Aivojen laajamittaiset verkostot",
        "Muisti, oppiminen ja ennakoiva prosessointi",
        "Minäkäsitys, huomio ja havainto",
        "Uni, valve ja vireystilan säätely",
        "Tietoisuuden teoriat ja niiden testattavuus",
        "Neuroplastisuus ja tutkimusmenetelmien rajat",
    )),
    ("03", "C. G. Jungin elämä, teokset ja historiallisen työn arviointi", (
        "Jungin elämä ja varhaiset vaikutteet",
        "Sairaalatyö, assosiaatiokokeet ja kompleksit",
        "Suhde Sigmund Freudiin ja teoreettinen erkaantuminen",
        "Mielikuvitus, Punainen kirja ja mustat muistikirjat",
        "Psykologiset tyypit ja niiden historiallinen konteksti",
        "Arkkityypit, kollektiivinen tiedostamaton ja mytologiat",
        "Alkemia, uskonto, symbolit ja synkronisiteetti",
        "Jungin vastaanotto, kritiikki ja nykyinen tutkimus",
    )),
    ("04", "Jungin käsitteet ja nykyiset vaihtoehtoiset tulkinnat", (
        "Varjo, persona ja minä",
        "Itse ja individuaatioprosessi",
        "Kompleksit ja tunnepitoiset muistot",
        "Unisymbolit ja kulttuurinen merkitys",
        "Anima, animus ja sukupuoliteorioiden historialliset rajat",
        "Arkkityyppien operationalisointi ja falsifiointi",
        "Kollektiivisen tiedostamattoman vaihtoehtoiset selitykset",
        "Jungilaisen tulkinnan ja neurotieteen ristikkäisarviointi",
    )),
    ("05", "Poikkeavat tajunnantilat ilman päihteitä", (
        "Uni, unennäkö ja selkounet",
        "Meditaatio ja tarkkaavuuden muuttuminen",
        "Hypnoosi ja suggestio",
        "Flow, luovuus ja intensiivinen keskittyminen",
        "Aistiärsykkeiden vähentäminen ja kokemus",
        "Rituaalit, musiikki ja kollektiivinen kokeminen",
        "Dissosiaatio, derealisaatio ja depersonalisaatio",
        "Mielekkyys, mystiseksi koettu tila ja tulkinnan rajat",
    )),
    ("06", "Psykoaktiivisten substanssien tieteellinen taksonomia", (
        "Psykoaktiivisuuden biologiset peruskäsitteet",
        "Serotonergiset psykedeelit ja reseptorijärjestelmät",
        "Dissosiatiivit ja tajunnankokemuksen muutos",
        "Entaktogeenit ja sosiaalisen kokemuksen tutkimus",
        "Kannabinoidit ja endokannabinoidijärjestelmä",
        "Stimulantit, lamaavat aineet ja opioidit",
        "Atyyppiset hallusinogeenit, kasvit ja sienet",
        "Uudet aineet, epävarmuus ja toksikologinen tiedonpuute",
    )),
    ("07", "Kokemuksen fenomenologia ja PsychonautWikin luokitus", (
        "Subjective Effect Indexin rakenne ja rajaukset",
        "Visuaalisten ilmiöiden luokitus",
        "Kuulohavaintojen ja aistikokemusten muutos",
        "Ajantajun, muistamisen ja ajatusten muutos",
        "Tunteiden, minuuden ja kehokokemuksen muutos",
        "Kielikuvat, symbolit ja kokemuksen tulkinta",
        "Kokemuskertomuksen vinoumat ja aineistonkeruun etiikka",
        "Subjektiivisen kuvauksen vertaaminen objektiivisiin mittauksiin",
    )),
    ("08", "Psykofarmakologia, kliininen näyttö ja turvallisuus", (
        "Farmakologisen vaikutusmekanismin ja kokemuksen ero",
        "Kliinisten tutkimusten asetelmat ja sokkoutus",
        "Psykedeelitutkimuksen historiallinen kehitys",
        "Mielenterveyden hoitoa koskevien tutkimusten näyttö",
        "Käytön terveysriskit ja erityiset riskiryhmät",
        "Lääkeinteraktiot, toksikologia ja terveydenhuollon tietolähteet",
        "Haittatapahtumat, raportointivirheet ja pitkäaikaisseuranta",
        "Mitä tutkimus ei vielä tiedä eikä voi suositella",
    )),
    ("09", "Kokemuskulttuuri, antropologia ja historia", (
        "Psykoaktiiviset aineet kulttuurihistoriassa",
        "Rituaalit ja uskonnolliset tulkintaperinteet",
        "Kulttuurienvälisen tutkimuksen eettiset rajat",
        "Mielikuvat, myytit ja populaarikulttuuri",
        "Erowidin arkiston tutkimusarvo ja tekijänoikeudet",
        "Yksilölliset kokemuskertomukset ja tutkimusmetodologia",
        "Kielen, musiikin ja taiteen muuttuvat kokemukset",
        "Lainsäädäntö, ihmisoikeudet ja kansanterveystieteet",
    )),
    ("10", "Teknologiat ja tajunnantilojen mittaaminen", (
        "EEG, MEG ja aivosähkökäyrän tulkinta",
        "fMRI ja aivojen toiminnalliset verkostot",
        "Biosignaalit, sydämen syke ja autonominen hermosto",
        "Puheen, ilmeiden ja katseen tutkimus",
        "Käyttäytymisdata ja kokemuksen raportointi",
        "Neuroteknologia ja BCI-järjestelmät",
        "Koneoppiminen, malliharhat ja mittausvirheet",
        "Yksityisyys, suostumus ja toistettavuus",
    )),
    ("11", "Narco Goatia, KLONE ja Council72", (
        "Paikallinen tietopankki ja lähteiden lisenssit",
        "Substanssien identiteettitunnukset ja ristiinviitteet",
        "Jungilainen tulkintakerros ilman todistusvaltaa",
        "Yhdeksän neuvostoringin tutkimustehtävät",
        "Väitteen lähdeketjun ja erimielisyyden dokumentointi",
        "Hakutulosten laatu, monikielisyys ja käännösten auditointi",
        "Kokemusmerkintöjen yksityisyyden eristäminen",
        "Tieteellisen lisäarvon ja kustannusten mittaaminen",
    )),
    ("12", "Avoimet kysymykset ja tuleva monitieteinen tutkimus", (
        "Voiko subjektiivista kokemusta vertailla objektiivisesti?",
        "Miten symbolikertomukset eroavat hermostollisista mekanismeista?",
        "Voiko Jungin arkkityyppihypoteeseja falsifioida?",
        "Kokemuksen, psykopatologian ja kulttuurin erot",
        "Tutkimustiedon jatkuva päivitys ja vanhentuminen",
        "Avoin tiede, aineistot ja tutkimusetiikka",
        "Council72:n vaihtoehtoiset hypoteesit ja kriittinen arviointi",
        "Narco Goatian seuraavien vuosien tutkimusohjelma",
    )),
)

def plan():
    rows=[]
    for number,title,chapters in VOLUMES:
        rows.append({
            "volume_id": number,
            "title_fi": title,
            "chapter_count": len(chapters),
            "chapters": [
                {"chapter_id": number + "-" + f"{index:02}",
                 "title_fi": chapter,
                 "content_status": "suunniteltu_ei_kirjoitettu",
                 "empirical_quality_check_required": True,
                 "rights_review_required_before_import": True}
                for index,chapter in enumerate(chapters,1)
            ]
        })
    return {
        "kind":"narco-goatia-research-book-plan-v1",
        "work_title":"Narco Goatia – Poikkeavien tajunnantilojen ja ihmismielen atlas",
        "lang":"fi",
        "volume_count":len(rows),
        "chapter_count":sum(x["chapter_count"] for x in rows),
        "volumes":rows,
        "source_registry":[{
            "name":x["name"],"url":x["url"],"rights":x["rights"]
        } for x in SOURCES],
        "original_finnish_outline":True,
        "chapters_written":0,
        "claims_scientifically_verified":False,
        "licensed_source_fulltext_included":False,
        "erowid_experiences_copied":False,
        "user_private_experience_logs_collected":False,
        "model_api_calls":0,"main_memory_write":False,
    }


def render_markdown():
    p=plan()
    sections=[
        "# " + p["work_title"],
        "",
        "**Tila:** alkuperäinen suomenkielinen sisällysluetteloluonnos;"
        " ei valmis kirja eikä tutkimusten vahvistus.",
        "",
        "Yleisperiaate: kokemuskertomus, historiallinen hypoteesi,"
        " tieteellinen katsaus ja kontrolloitu tutkimus merkitään eri tasoihin.",
        "Lähdetekstiä ei kopioida tai käännetä ilman lisenssiä ja"
        " tekijätietojen säilyttämistä.",
        "",
    ]
    for volume in p["volumes"]:
        sections += [
            "## Osa " + volume["volume_id"] + ": " + volume["title_fi"], ""
        ]
        for chapter in volume["chapters"]:
            sections.append("### " + chapter["chapter_id"] + " " + chapter["title_fi"])
            sections.append("")
            sections.append("*Tila: suunniteltu; lähde- ja vertaisarviointi puuttuvat.*")
            sections.append("")
    sections += [
        "## Lähdepohjan periaatteet", "",
        "PsychonautWiki: lisenssiehtojen mukaiset lähdelinkit, versiot ja hyväksytyt käännökset.",
        "Erowid: alkuperäisten sivujen linkit; kokemusaineiston analyysille haettava lupa.",
        "C. G. Jung: kirjallisuusviitteet ja alkuperäiset suomalaiset analyysit; "
        "kustantajan tekstejä ei kopioida.",
        "Tieteelliset lähteet: DOI/PMID, menetelmät, rajoitukset, tutkimusvuosi "
        "ja riippumaton arviointi.",
        "",
    ]
    return "\n".join(sections) + "\n"


def main(argv=None):
    parser=argparse.ArgumentParser(
        description="Narco Goatia - suuren suomalaisen tietoteoksen suunnitelma"
    )
    parser.add_argument("--output",type=Path)
    args=parser.parse_args(argv)
    if args.output:
        write_new_report(args.output.expanduser(),render_markdown(),
                         Path.cwd().resolve())
        print(json.dumps({"kind":"narco-goatia-book-outline-created",
                          "output":str(args.output),"chapters":96,
                          "chapters_written":0,"model_api_calls":0}))
    else:
        print(json.dumps(plan(),ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
