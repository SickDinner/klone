# KLONE / Kultakantiset – erillinen henkilökohtainen perusteoskirjasto

**Tila:** erillinen, toistaiseksi yhdistämätön kehityshaara feat/klone-golden-library-only-20261202. Teknisesti pinottu Narco Goatiaan (PR #320).

## 1. Kaksi erillistä projektia

KLONEen jäävät Kultakantiset, Narco Goatia, PiHKAL, TiHKAL, PsychonautWiki, Erowid, Jungin tutkimus, Knowledge Atlas ja Council72. Kultakantiset on omistajan nimenomaisesti valitsemien kirjojen, elokuvien, musiikin, pelien, harrastusten ja muiden hänelle tärkeiden asioiden kirjasto.

**Noki, Aapiskukko, Pöllö, Kipinä, Satukomitea ja virtuaalikoti eivät kuulu tähän kehityshaaraan.** Ne siirtyvät itsenäiseen Android-harrasteprojektiin. Tässä haarassa ei ole shadow_home.py-, golden_shadow_api.py-, golden-shadow.html- eikä pelimoottorikoodia. Uutta virtuaalimaailmaa ei kytketä KLONEn Memory Coreen eikä hypervisorin valtuuksiin.

Kultakantinen merkitsee henkilökohtaista merkitystä, ei tieteellistä totuutta, teoksen käyttöoikeuden siirtymistä eikä lupaa tehdä käyttäjästä piilotettuja persoonallisuus- tai terveydentilapäätelmiä.

## 2. Ensimmäiset kaksi Kultakantista

Vain käyttäjän nimenomaisesti nimeämät teokset saavat automaattisen alkustatuksen:

- Alexander ja Ann Shulgin: PiHKAL: A Chemical Love Story (1991)
  https://www.erowid.org/library/books_online/pihkal/pihkal.shtml
- Alexander ja Ann Shulgin: TiHKAL: The Continuation (1997)
  https://www.erowid.org/library/books_online/tihkal/tihkal.shtml

Erowidin digitaaliset julkaisut kattavat kirjojen toiset osat. Ensimmäisten osien tekijänoikeudet on pidätetty. Toisen osan mahdollisella ei-kaupallisella jälleenjulkaisulla on muun muassa alkuperäisten ilmoitusten säilyttämiseen liittyviä ehtoja. Tarkista molempien sivujen alkuperäiset copyright-ehdot sekä mahdollisten käännösten ja kuvien oikeudet erikseen.

**Tämä koodiversio ei kopioi tai suomenna teosten kokotekstejä, eikä kerää kemiallisia valmistus- tai käyttöprotokollia.** Digitaalisuus tarkoittaa tässä lähteistettyä bibliografista merkintää ja linkkiä Erowidin luvallisesti julkaisemaan versioon, ei kokonaista teosta KLONEn muistissa.

## 3. Tietokanta ja omistajan hallinta

Erillinen SQLite-tietokanta: ~/klone-var/golden-library/golden_library.sqlite3.

Merkinnällä on tunniste, nimi, tekijä, vuosi, mediatyyppi, käyttäjän itsensä kuvaama merkityksen syy, lähdelinkki, tekijänoikeustila ja valitut teemasanoitukset.

- Uusi Kultakantinen vaatii omistajan nimenomaisen valinnan.
- Omistaja voi myös peruuttaa statuksen. Alkukirjojen peruuttaminen tallentaa estomerkinnän, jotta käynnistys ei palauta niitä itsestään.
- Valintaa ja sen perumista koskeva minimaalinen auditointi säilytetään.
- Selaimen GET-rajapinnat käyttävät todellista SQLite mode=ro -avausta.
- API estää muut kuin loopback-asiakkaat. Tämä ei ole autentikointi: pidä palvelin paikalliseen osoitteeseen sidottuna.
- Käyttäjän henkilökohtaista terveystietoa, päiväkirjoja tai sähköposteja ei haeta.
- Suuri kirjasto on mahdollinen, mutta ensimmäinen motiivivertailu tutkii resurssien säästämiseksi enintään 300 teosta ja ilmoittaa osittaisuudesta.

## 4. Narco Goatia -tutkimussillat

Kultakantisten kuratoidut teemat voidaan yhdistää Narco Goatian julkisiin käsitetunnuksiin. Yhdysverkko esittää vain **tutkimuskysymyksiä**:

- Miten farmakologian historiallinen käsitteistö eroaa nykyisistä luokituksista?
- Miten kokemuskerronnan valikoitumisharhat muuttavat tajunnantilojen tulkintaa?
- Millä tavoin Jungin symboleihin perustuva malli voidaan asettaa vastakkain empiiristen selitysten kanssa?
- Mitä eroa on kokemuksen fenomenologialla ja neurotieteellisillä mittareilla?

Motiiviosuma ei vahvista väitettä teoksen varsinaisesta sisällöstä, tieteellisestä tuloksesta tai käyttäjän persoonallisuudesta. Ei GPT-kutsuja, ei automaattisia tutkimuskokeita.

Jos paikallinen Narco Goatia -tietokanta on jo olemassa, tutkimussilta varmistaa siihen viitattujen käsitetunnusten olemassaolon aidolla SQLite mode=ro -avaamisella. Hakupaketti näyttää käsitteen suomalaisen nimen ja näyttöluokan sekä jo indeksoidut julkiset lähdeviitteet. Jos tietokantaa ei ole, haku merkitään keskeneräiseksi eikä uutta tietokantaa luoda. Lähteen löytyminen indeksistä ei ole tieteellisen väitteen varmennus.

## 5. Android / Termux

Käyttö ja testaus:

    cd ~/klone-arxiv-e1 || exit 1
    git fetch origin feat/klone-golden-library-only-20261202 || exit 1
    git switch --detach FETCH_HEAD || exit 1

    bash scripts/klone-golden-library-phone.sh test || exit 1
    bash scripts/klone-golden-library-phone.sh init || exit 1
    bash scripts/klone-golden-library-phone.sh catalog
    bash scripts/klone-golden-library-phone.sh search "PiHKAL"
    bash scripts/klone-golden-library-phone.sh connections
    bash scripts/klone-golden-library-phone.sh research

Näihin komentoihin ei tarvita API-avainta, ulkoista hakua eikä mallikutsuja.

Kun päivitetty KLONEn FastAPI on hallitusti käynnissä, selainosoite on:

http://127.0.0.1:8000/golden-library

Vain lukevat paikalliset API-reitit:

- /api/golden-library/plan
- /api/golden-library/status
- /api/golden-library/catalog
- /api/golden-library/search
- /api/golden-library/entry/{entry_id}
- /api/golden-library/connections
- /api/golden-library/research

### Esimerkki uuden Kultakantisen omistajavahvistuksesta

Tämä on vain keksitty esimerkki, ei automaattinen käyttäjän suosikki:

    bash scripts/klone-golden-library-phone.sh add \
      --entry-id oma-esimerkkiteos \
      --title "Omistajan erikseen valitsema teos" \
      --creator "Tunnettu tai tuntematon tekijä" \
      --type kirja \
      --year 2026 \
      --motifs "tietoisuus,historia,symbolit" \
      --why "Omistajan itse kuvaama erityinen merkitys." \
      --url "owner://no-source-link" \
      --owner-confirmed

Omistaja voi myös korjata olemassa olevan teoksen omia
teemoja ja merkityssyytä ilman poistamista:

    bash scripts/klone-golden-library-phone.sh revise \
      --entry-id pihkal \
      --motifs "tietoisuus,historia,symbolit" \
      --why "Omistajan erikseen vahvistama uusi kuvauksensa." \
      --owner-confirmed

Edellä oleva komento on esimerkki. Älä suorita sitä,
ellei omistaja oikeasti halua muuttaa tätä teosta.

Omistaja voi myöhemmin käyttää remove-alikomentoa peruuttaakseen statuksen. Tämä ei poista teosta muiden yleissivistyskirjastojen lähdehakemistoista, vain sen erityisaseman Kultakantisissa.

## 6. Aiempi yhdistetty PR #321

PR #321 sisältää historiallisen prototyypin, jossa kirjastoa ja virtuaalihahmoja kehitettiin yhdessä. Uuden päätöksen jälkeen sen koodia **ei tule yhdistää KLONEen sellaisenaan**. Pidä historiallinen commit tarkasteltavissa erillisen Android-harrasteprojektin referenssinä, mutta käsittele tämän uuden kehityshaaran Kultakantiset ainoana oikeana KLONE-toteutusehdotuksena.

## 7. Kehitysjono

1. Käyttäjän erikseen valitsemat uudet perusteokset eri medioista.
2. Teosten vakaat ulkoiset tunnisteet (ISBN, Wikidata, julkaisu-ID) ja oikeuksien tarkistus.
3. Tarkistettujen alkuperäislähteiden luvalliset suomennokset ja versiohistoria.
4. Rakenteinen symboli-, teema- ja historiallinen käsiteverkko.
5. Narco Goatian sekä laajemman Knowledge Atlaksen lähdesidonnaiset vertailut.
6. Erilliset, korjattavat ja hylättävät tulkintahypoteesit; ei piilotettuja henkilöprofiileja.
7. Omistajan hyväksymä tutkimusnäkymä ja laajan kirjaston tehokkaampi indeksointi.

Kultakantinen on henkilökohtaisen kulttuurin peruskivi, ei KLONEn valta- tai totuuskerros.


## 8. Knowledge Atlas - yhdistetään todellisiin lähderevisioihin

Kultakantisen teemoista johdetaan hakuvihjeitä
paikallisen Knowledge Atlaksen Wikipedia-otsikoihin.
golden_atlas_bridge.py ei tee verkkohakua,
kopioi Wikipedian artikkeleita Kultakantisiin,
alusta tietokantaa tai muokkaa toista tietokantaa.

Sallittu tiedonvälitys: kieli, page ID, revision ID,
version aikaleima, pysyvä lähde-URL, lisenssi,
muokkaushistoria ja katkaistun tekstin merkintä.

SQLite avataan mode=ro- ja query_only-tilassa.
Vain aidot paikalliset artikkeliosumat palautetaan.
Henkilökohtaisen teoksen ja aiheen välinen motiivi
on tutkittava yhteysehdotus, ei tieteellinen tulos.

Reitti: /api/golden-library/atlas.

## 9. Mitattava kolmen kirjaston tilanne

golden_overview.py kokoaa vain lukemalla:

- Omistajan valittujen Kultakantisten todellinen lukumäärä.
- Knowledge Atlaksen tallennetut Wikipedia-artikkelit
  kielikohtaisine määrineen. 72 000 on tavoite,
  ei väite ladatusta aineistosta.
- Narco Goatian paikalliset käsitteet ja
  indeksoidut PsychonautWiki-lähdeviitteet.

Puuttuva tietokanta näkyy nollana ja tilana
"ei alustettu", eikä käyttö käynnistä aineiston
automaattista keräämistä tai mallikutsuja.

Reitti: /api/golden-library/overview.

## 10. Tekninen eheys ja yksityiset varmuuskopiot

golden_library_maintenance.py tarjoaa kolme
omistajan paikallista ylläpitotoimintoa:

- Health: SQLite quick_check vain lukevana
  toimintona. Tämä mittaa teknistä eheyttä,
  ei teosten tai tieteellisten väitteiden totuutta.
- Export: käyttäjän erikseen vahvistama JSON-vienti
  uuteen olemassa olevan hakemiston tiedostoon.
  Oletuksena henkilökohtaisen merkityksen
  muistiinpanot peitetään. Täysi vienti vaatii
  erillisen include-personal-notes-valinnan.
  Tiedostoa ei koskaan ylikirjoiteta.
  Posix-ympäristössä pyydetään 0600-oikeutta.
- Verify: SHA-256-tarkisteen vertailu paikalliseen
  tiedostoon. Tarkiste ei ole aitouden,
  tieteellisen pätevyyden eikä digitaalisen
  allekirjoituksen tae, jos joku voi muuttaa
  myös tarkistetta.

Termux-komennot:

    bash scripts/klone-golden-library-phone.sh health

    mkdir -p ~/klone-var/golden-library/backups

    bash scripts/klone-golden-library-phone.sh export \
      --output "$HOME/klone-var/golden-library/backups/kultakantiset-oma-v1.json" \
      --owner-confirmed

    bash scripts/klone-golden-library-phone.sh verify \
      --file "$HOME/klone-var/golden-library/backups/kultakantiset-oma-v1.json"

Tämä vienti on oletusarvoisesti peitetty.
Myös teosten nimet ja valinnat voivat olla
yksityisiä. Älä julkaise vientiä automaattisesti
GitHubissa, pilvessä tai jaetussa kansiossa.
Turvallisuussyistä selain ei voi käynnistää
vientitiedoston luomista.

Reitti: /api/golden-library/health.

## 11. Testaussuunnitelma ennen käyttöönottoa

GitHub Actions ja Termux käyttävät kaikkia
test_golden_*.py-tiedostoja: Kultakantiset,
Narco Goatia -viitteet, Knowledge Atlas -silta,
tietokantojen kattavuus, omistajan peruutusoikeus,
lähteiden lisenssit, yksityinen varmuuskopiointi,
tarkisteen muuttumisen havaitseminen,
SQLite-tilan rajaaminen ja vain localhostissa
sallittavat henkilökohtaiset kirjaston haut.

Yhteensopivuustestit koskevat myös olemassa
olevia Narco Goatia-, Knowledge Atlas-
ja Council72-osajärjestelmiä.

Todellisen GitHub Actions -ajon tulee
läpäistä testit ennen PR:n yhdistämistä,
ja vielä erikseen on suoritettava Android 16:n
Termux-koe käyttäjän omalla puhelimella.
Koodaussessio ei yksin ole tuotantovarmennus.

Virtuaalihahmot, Satukomitea ja hahmojen
pelimaailma jäävät kokonaan itsenäiseen
Android-harrasteprojektiin.
