# KLONE Kultakantiset + Varjokerros (”Minun kummitukseni”) – arkkitehtuuri v0.1

## Tavoite

KLONE saa kaksi omistajan toivomaa, erillistä ja toisiinsa hallitusti
liittyvää kokonaisuutta:

1. **Kultakantiset — oma merkityskirjasto.** Vain käyttäjän
   valitsemat kirjat, elokuvat, musiikki, pelit, harrastukset, hahmot,
   historiallisen kiinnostuksen kohteet ja muut kulttuuriset teokset
   saavat henkilökohtaisen ”kultakantisen” statuksen. Status
   merkitsee merkityksellisyyttä käyttäjälle, ei tieteellistä
   totuusarvoa, lupaa kopioida tekstiä tai oikeutta tehdä
   päätöksiä käyttäjän puolesta.
2. **Varjokerros — Satukomitean virtuaalikoti.** Noki-korppi,
   Aapiskukko, Pöllö ja alkuperäinen Kipinä asuvat erillisessä
   kuvitteellisessa maailmassaan. Ne ovat viihteellisiä
   kommentaattoreita, eivät KLONEn päättävä tai muistia
   muokkaava ”toinen neuvosto”. Ne eivät osallistu
   Council72:n päätöksiin eikä muuta hypervisorin sääntöjä.

Molemmat muodostavat yhdessä käyttäjän nimeämän ”Minun
kummitukseni” -aihepiirin, mutta pysyvät erillisinä tietovarastoina
ja ohjelmakomponentteina.

## PiHKAL ja TiHKAL — ensimmäiset kaksi Kultakantista

Nämä ovat **ainoat automaattisesti kultakantisen statuksen saavat
kirjat**, koska käyttäjä valitsi juuri ne nimenomaisesti 2.12.2026.

- PiHKAL: A Chemical Love Story (Alexander ja Ann Shulgin, 1991):
  https://www.erowid.org/library/books_online/pihkal/pihkal.shtml
- TiHKAL: The Continuation (Alexander ja Ann Shulgin, 1997):
  https://www.erowid.org/library/books_online/tihkal/tihkal.shtml

Julkaisut on jaettu kertovaan ensimmäiseen osaan ja
jälkimmäiseen tutkimukselliseen osaan. Erowid tarjoaa
molempien kirjojen toisen osan digitaalisena, kirjoittajien
luvalla. **Ensimmäiset osat eivät ole yleisesti
uudelleenjulkaistavia**, ja etenkin TiHKALin II osan
ei-kaupalliseen edelleenlevitykseen liittyy ehtoja,
jotka tulee tarkistaa alkuperäisestä sivusta.

Tämä v0.1 **ei lataa, kopioi tai suomenna** alkuperäisten
teosten kokotekstejä, eikä rakenna kemiallisista
menetelmistä käytännön valmistus- tai käyttöohjeita.
Alkuperäinen teos säilyy linkitettynä bibliografisena
perusteoksena; Narco Goatia voi käyttää teosten historiaa,
tutkimusviitteitä, käsitteitä ja alkuperää asianmukaisina
viitteinä. Tekijänoikeuslupa ja käytettävä tallennustapa
tarkistetaan ennen sisällön myöhempää tuontia.

Muut teokset (esimerkiksi elokuvat, levyt, pelit) pysyvät
alustavina ehdotuksina, kunnes omistaja valitsee ne.
Tyler Durden -esimerkki ei tarkoita, että Fight Club
olisi automaattisesti nimetty Kultakantiseksi.

## Kultaisen kirjaston tietomalli

Jokaiselle Kultakantiselle:

- ID, alkuperäinen nimi, teoksen tekijä/toteuttaja,
  julkaisuvuosi, mediatyyppi ja alkuperäisen lähteen linkki;
- käyttäjän itsensä kuvaama merkityksen syy, erillinen
  valinnan alkuperä ja valinnan päivä;
- kuratoituja teemoja (esim. symboliikka, muisti,
  tiede, kulttuurihistoria, yksilöllisyys, luovuus);
- lisenssi- ja digitaalisen saatavuuden merkintä;
- ei luvattomia kopioita, automaattista teoksen
  arvoasteikkoa eikä oletusta käyttäjän terveydentilasta.

**GoldenLibrary** kirjoittaa erilliseen SQLite-tiedostoon
~/klone-var/golden-library/golden_library.sqlite3.

Uusiin teoksiin vaaditaan erillinen omistajan vahvistus
CLI-komennossa. Kultakantiset eivät kasva automaattisesti
klikkauksista, hiljaisista suosituksista tai selailuhistoriasta.

Kultakantisen statuksen voi myös peruuttaa nimenomaisella
omistajan vahvistuksella. Koska PiHKAL ja TiHKAL ovat
alkuun lisättäviä käyttäjän nimeämiä teoksia, erillinen
poistamisen tunniste estää niiden automaattisen paluun
seuraavalla ohjelmakäynnistyksellä. Kirjaston teosmerkintä
ja siihen kirjoitettu merkityksen syy poistuvat; erillinen
minimaalinen omistajuus- ja peruuttamisauditointi säilyy.


### Motiiviverkko / hypoteesit

Tässä ensimmäisessä versiossa järjestelmä etsii kahden
omistajan valitseman teoksen yhteisiä, valmiiksi kuratoituja
teemasanoja. Tuloksena on selitetty yhteysehdotus,
ei tiedollinen tai psykologinen johtopäätös.

Myöhemmissä vaiheissa:
- tarkistettu henkilöhahmojen, symbolien, elokuvakohtausten,
  laulutekstien, äänimaailmojen ja historiallisten henkilöiden
  suhteiden ontologia;
- kahden toisistaan riippumattoman analyysimenetelmän
  löytämät yhteydet, vahvistus ja falsifiointi;
- omistajan itse hyväksymä arvojen, estetiikan ja
  elämänfilosofisten teemojen kartta, jota omistaja voi
  muokata ja vastustaa;
- yksityiset aiheet vain erikseen rajatulla,
  peruttavalla ja auditoitavalla suostumuksella;
- kiinnostuksen ja merkityksen muutokset ajan myötä
  ilman käyttäjän piilotettua pisteytystä.

Tavoitteena on tutkia *millaisia merkityksiä ihminen
teoksille antaa*, ei ”todistaa elämän tarkoitusta”
tai tehdä salaisia persoonallisuusdiagnooseja.

## Satukomitean neljä alkuperäistä hahmoa

**Noki, pohjoinen korppihenki.**
Sanansaattaja ja kujeilija; mustanharmaa retropikselitaide,
kirjastoilmoitukset, sanaleikit, synkkä huumori,
yllätykselliset kommentit. Korpin torni.

**Aapiskukko.**
Tärkeilevä, lämmin mutta pedantti opettaja, joka vaatii
määritelmiä ja lähteitä. Aapissali.

**Pöllö.**
Filosofinen, skeptinen tarkkailija; suhtautuu
olemassaoloon vakavasti ja sanaleikkeihin
vastahakoisen myönteisesti. Pöllön ullakko.

**Kipinä.**
Oma alkuperäinen kapinahahmo: kyseenalaistaa,
keskeyttää ja keksii *vain turvallisia fiktiivisiä
jekkuja virtuaalikotiin*. Tyler Durdenin kaltainen
yleinen vastarannankiisken arkkityyppi voi
inspiroida dialogia, mutta hahmo ei ole
copyright-hahmon kopio tai olemassa olevan
näyttelijän äänen toisinto. Satulaboratorio.

Kodin viides tila, **Varjopiha**, on väljemmän
leikin, lepohetkien ja myöhemmän virtuaalilemmikkisilmukan
alue. Ensimmäinen UI piirtää hahmojen yksinkertaiset
CSS-liikeanimaatiot. Varsinainen pikselispritearkisto,
ääni, tilarajat, itsenäinen mutta täysin virtuaalinen
päivärytmi ja laajennettu 3D-koti ovat seuraavia vaiheita.

### Hahmojen keskustelujen tutkiminen

Ensimmäinen prototyyppi käyttää kuutta
omaa käsikirjoitettua fiktiivistä neljän hahmon
ryhmäkeskustelua, joita voidaan toistaa deterministisesti.
Kaikki hahmot tietävät KLONEn toimintaa kuvaavat
yleisluonteiset rajatut tapahtumatyypit, mutta
**eivät pääse KLONEn sisäisiin lokeihin**.

Jatkovaiheen keskustelumittarit:

- Hahmokohtainen puheenvuorojen määrä ja monipuolisuus.
- Eroavaisuudet, myötäily, kysymykset ja luovuus.
- Vitsien toistuminen ja keskustelun sisäinen johdonmukaisuus.
- Simuloidun maailman tapahtumat vs. todellisen KLONEn havainnot.
- Reilun roolijaon ja käyttäjän hyväksymän tilanteen tarkistus.
- Selittävä palaute, jossa fiktiota ei käsitellä todistettuna faktana.

**Yksikään hahmo ei tee käytännön pilaa oikealle henkilölle
eikä ota yhteyttä ulkoisiin palveluihin**. Hahmot voivat
keksiä virtuaaliympäristön pilakilpailuja ja
tarinoita, joiden ulkoinen vaikutus on nolla.

## Yksityisyys: arkkitehtuurin pääraja

Toteutuksen nykyinen tietovirta:

Omistajan erikseen valitsema teos
→ Kultakantinen bibliografinen tietokanta
→ vain lukeva REST API
→ teosgalleria.

Manuaalisesti valittu, _sanitoitu tapahtumatyyppi_
→ Satukomitean simulaattori
→ vain fiktiivinen keskustelu
→ käyttöliittymän animaatio.

**Kielletty ilman tulevaa nimenomaista erillistä
toteutusta ja suostumusta:**
- Memory Core -tietokannan tai health/genomics-huoneiden luku.
- Käyttäjän mielenterveyden tai lääkehistorian piilotettu analyysi.
- Yksityisten sähköpostien, selaushistorian ja liiketietojen
  automaattinen profilointi.
- Hahmojen pääsy API-avaimiin, työkaluihin, komentoihin tai
  ostoksiin.
- Kirjaston valintojen pitäminen varsinaisen neuvoston
  sitovina tieteellisinä tai eettisinä päätelminä.
- Taustalla ajettava maailma ilman käyttäjän
  erikseen sopimaa ajastusta tai omistajuutta.

## Termux / Android

Ensimmäinen versio ja testit:

    cd ~/klone-arxiv-e1 || exit 1
    git fetch origin feat/golden-library-shadow-home-20261202 || exit 1
    git switch --detach FETCH_HEAD || exit 1

    bash scripts/klone-golden-shadow-phone.sh test
    bash scripts/klone-golden-shadow-phone.sh init
    bash scripts/klone-golden-shadow-phone.sh catalog
    bash scripts/klone-golden-shadow-phone.sh connections
    bash scripts/klone-golden-shadow-phone.sh cast
    bash scripts/klone-golden-shadow-phone.sh scene golden_shelf_updated 1 "PiHKAL ja TiHKAL"

Kaikki komennot ovat offline, eikä niihin tarvita
OPENAI_API_KEY-muuttujaa. Ne eivät lataa kirjoja.

Kun KLONEn palvelin on päivitetty ja käynnistetty
hallitusti uudelleen:

http://127.0.0.1:8000/golden-shadow

Rajapinnat:
- /api/golden-shadow/plan
- /api/golden-shadow/status
- /api/golden-shadow/library/catalog
- /api/golden-shadow/library/connections
- /api/golden-shadow/shadow/cast
- /api/golden-shadow/shadow/home
- /api/golden-shadow/shadow/scene

Selaimen GET-rajapinnat käyttävät kirjaston
todellista SQLite mode=ro -avausta.
Varjokerros ei käytä kirjaston tietokantaa ollenkaan,
vaan simulaatio saa vain manuaalisesti valitun
ei-sensitiivisen tapahtumalajin.

### Lisää uusi omistajan valitsema kultakantinen myöhemmin

Tämä on esimerkki *keksitystä teoksesta*,
ei suositus eikä todellinen käyttäjän suosikki.

    bash scripts/klone-golden-shadow-phone.sh add \
      --entry-id oma-esimerkkiteos \
      --title "Oma esimerkkiteos" \
      --creator "Omistajan valitsema" \
      --type taide \
      --year 2026 \
      --motifs "taide,symbolit,muisti" \
      --why "Omistaja valitsi tämän henkilökohtaiseksi perusteokseksi." \
      --owner-confirmed

Kultakantinen voidaan poistaa, jolloin myöskään
alkusiemennys ei palauta sitä:

    bash scripts/klone-golden-shadow-phone.sh remove \
      --entry-id pihkal --owner-confirmed

Sitä ennen omistajan on syytä tarkistaa oikea teostunniste;
poiston jälkeen varsinaista merkitysmerkintää ei palauteta
automaattisesti. Auditointiin jää minimaalinen teoksen
ID ja poistotapahtuma.

Julkaisuhenkilöiden, kirjojen tai elokuvien
siteerausta/kuvien kopiointia ei tehdä tämän
komennon perusteella. Kultakantinen on ensisijaisesti
omistettu _merkityksellisyysluokka_.

## Suunnitellut seuraavat kehitysvaiheet

1. **Valinnat ja teostunnisteet.** Omistaja nimeää
   ensimmäiset 20–100 perustavaa teosta ja kiinnostuksenkohdetta.
   Eri mediat sidotaan elokuvien, musiikin, kirjojen ja
   pelien vakaisiin tunnisteisiin.
2. **Lähde- ja tekijänoikeusportti.** Luvallisten
   omien e-kirjatiedostojen indeksointi, luvalliset
   otteet, sisällön ja alkuperän selkeä erottelu.
3. **Motiiviverkko.** Käsite-, symboli-, tunne- ja
   estetiikkasuhteiden ehdotukset lähteittäin, ihmisen
   hylkäys/korjausmerkintöineen.
4. **Tutkimuslaboratorio.** Poikkimediaalisia hypoteeseja,
   kriittiset vastahypoteesit, ajalliset trendit ja
   falsifiointiehdot. Ei automaattista persoonallisuusdiagnoosia.
5. **Hahmojen ääni ja sprite.** Originaalit animaatiot,
   omat äänet ja käyttäjän valitsema mahdollinen ääneenlukutila.
6. **Yksisuuntainen turvallinen tapahtumakanava.**
   Vain erikseen valitut julkiset KLONE-muutostyypit,
   sanitoidut kohteet ja selvä omistajan hyväksyntä.
7. **Virtuaalilemmikkien maailma.** Hahmokohtaiset
   käyttäytymistilat, tilamuisti omassa sandboxissaan,
   reilu huumori, vuorovaikutuksen mittarit ja replay.
8. **Kultaisen ja varjomaailman kohtaaminen.**
   Hahmot voivat viihteellisesti keskustella
   uusista Kultakantisista ja Narco Goatian löydöistä.
   KLONE itse pysyy järjestelmällisenä ja auditoituna.

Päätavoite on rakentaa käyttäjän oma kulttuurinen
ja filosofinen universumi niin, ettei kukaan,
ei edes hyvää tarkoittava tekoäly-korppi,
saa käyttöoikeuksia vain siksi että se on hauska.
