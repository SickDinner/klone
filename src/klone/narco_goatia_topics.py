"""Narco Goatia: curated Finnish taxonomy and source rights.

No operational drug instructions. Source titles, concepts and research
leads are indexes, not safety/clinical verification or model memories.
"""
from __future__ import annotations

VERSION = "narco-goatia-taxonomy-v1"
KIND_ORDER = (
    "substanssi", "subjektiivinen_vaikutus", "tajunnantila",
    "jung_kasite", "tutkimus", "menetelma", "turvallisuus",
    "historia", "kasitteet"
)
EVIDENCE_LEVELS = (
    "alkuperaislahde_tarkistamatta", "kokemusraportti",
    "teoreettinen_tulkinta", "tutkimusviite", "vertaisarvioitu_tarkistamatta",
    "ammattilaisarvioitu"
)
LICENSE_CHOICES = (
    "cc_by_sa_4_unless_excepted", "rights_reserved_permission_required",
    "publisher_rights_review_required", "own_original_metadata"
)

SOURCES = (
    {
        "id": "narco_goatia_editorial", "name": "KLONE Narco Goatia - oma suomalainen käsitteistö",
        "url": "https://github.com/SickDinner/klone",
        "rights": "own_original_metadata",
        "reuse": "original_written_finnish_material_no_source_fulltext",
        "collector": "curated_offline",
        "scope": "terminology_ontology_and_research_plan",
    },
    {
        "id": "psychonautwiki", "name": "PsychonautWiki",
        "url": "https://psychonautwiki.org/wiki/Main_Page",
        "rights": "cc_by_sa_4_unless_excepted",
        "reuse": "verify_per_page_license_keep_revision_attribution_and_sharealike",
        "collector": "explicit_bounded_mediawiki_metadata_only",
        "scope": "substance_index_effect_index_non_drug_methods",
    },
    {
        "id": "erowid", "name": "Erowid",
        "url": "https://www.erowid.org/",
        "rights": "rights_reserved_permission_required",
        "reuse": "links_and_own_independent_metadata_only_no_experience_mining",
        "collector": "manual_links_only",
        "scope": "experience_reports_cultural_history_and_education",
        "permissions": "https://www.erowid.org/general/about/about_copyrights.shtml",
    },
    {
        "id": "jung_bibliography", "name": "C. G. Jung - tieteellinen ja historiallinen kirjallisuus",
        "url": "https://press.princeton.edu/collected-works/collected-c-g-jung",
        "rights": "publisher_rights_review_required",
        "reuse": "bibliographic_metadata_and_original_finnish_analyses_only",
        "collector": "manual_reviewed_bibliography",
        "scope": "analytical_psychology_primary_and_critical_history",
    },
    {
        "id": "pubmed", "name": "PubMed ja PubMed Central",
        "url": "https://pubmed.ncbi.nlm.nih.gov/",
        "rights": "publisher_rights_review_required",
        "reuse": "metadata_doi_pubmed_links_and_license_reviewed_open_access_only",
        "collector": "future_official_api_metadata",
        "scope": "clinical_neuroscience_trials_and_systematic_reviews",
    },
    {
        "id": "wikipedia", "name": "Wikipedia / KLONE Knowledge Atlas",
        "url": "https://fi.wikipedia.org/wiki/Etusivu",
        "rights": "cc_by_sa_4_unless_excepted",
        "reuse": "separate_existing_knowledge_atlas_with_revision_attribution",
        "collector": "existing_local_knowledge_atlas",
        "scope": "general_education",
    },
)

# Original Finnish descriptions; do not present Jung's conceptual frameworks
# as verified neurological structures. No verbatim translation of publishers.
JUNG_CONCEPTS = (
    ("jung-varjo", "Varjo", "Shadow", "Tiedostamattomiksi koetut, torjutut tai vähemmän hyväksytyt persoonallisuuden puolet Jungin tulkintamallissa.", "teoreettinen_tulkinta"),
    ("jung-persona", "Persoona / naamio", "Persona", "Sosiaalisissa rooleissa esiin tuleva minäkuvan osa, jota voidaan verrata rooliodotuksiin.", "teoreettinen_tulkinta"),
    ("jung-minuus", "Itse / minuus", "Self", "Jungin teoreettinen kokonaisuuskäsite tietoisen ja tiedostamattoman psyyken suhteesta.", "teoreettinen_tulkinta"),
    ("jung-ego", "Minä", "Ego", "Tietoisen minäkäsityksen järjestävä keskus Jungin terminologiassa; ei sama kuin neurotieteellinen mitta.", "teoreettinen_tulkinta"),
    ("jung-individuaatio", "Individuaatio", "Individuation", "Jungin kuvaama yksilöllistymisen ja psyykkisten ristiriitojen työstämisen prosessi.", "teoreettinen_tulkinta"),
    ("jung-arkkityyppi", "Arkkityyppi", "Archetype", "Toistuvia symbolisia tai kokemuksellisia kuvioita kuvaava Jungin tulkintakäsite; synnynnäisyydestä ja universaaliudesta kiistellään.", "teoreettinen_tulkinta"),
    ("jung-kollektiivinen", "Kollektiivinen tiedostamaton", "Collective unconscious", "Historiallinen hypoteesi yksilöiden yhteisistä psyykkisistä rakenteista, jota ei pidä merkitä empiirisesti vahvistetuksi.", "teoreettinen_tulkinta"),
    ("jung-synkronisiteetti", "Synkronisiteetti", "Synchronicity", "Jungin merkityksellisiin yhteensattumiin liittyvä tulkinta; ei osoitus yliluonnollisesta syy-yhteydestä.", "teoreettinen_tulkinta"),
    ("jung-kompleksi", "Kompleksi", "Complex (psychology)", "Tunnepitoisten muistojen ja merkitysten kokonaisuuksia kuvaava historiallinen käsite.", "teoreettinen_tulkinta"),
    ("jung-unisymboliikka", "Unisymboliikka", "Dream symbolism", "Unissa koettujen symbolien tulkintaperinteitä; yksittäisen symbolin merkitys ei ole yleispätevä diagnoosi.", "teoreettinen_tulkinta"),
    ("jung-aktiivinen-mielikuvitus", "Aktiivinen mielikuvitus", "Active imagination", "Historiallinen kuvitteluun ja sisäiseen dialogiin perustuva menetelmä; ei välttämättä turvallinen tai hyödyllinen kaikille.", "teoreettinen_tulkinta"),
    ("jung-tyypit", "Psykologiset tyypit", "Psychological Types", "Jungin typologia introversiosta, ekstroversiosta ja psyykkisistä toiminnoista; ei yksin validoitu persoonallisuusmittari.", "teoreettinen_tulkinta"),
    ("jung-anima-animus", "Anima ja animus", "Anima and animus", "Jungin historialliset sukupuolittuneet symbolikäsitteet; eivät kuvaa kaikkia nykyisiä sukupuolen tai identiteetin malleja.", "teoreettinen_tulkinta"),
    ("jung-symboli", "Symboli ja merkitys", "Symbol and meaning", "Kokemuksen kulttuurisia ja henkilökohtaisia merkitystasoja kuvaava näkökulma; ei erillinen biologinen mekanismi.", "teoreettinen_tulkinta"),
)

ALTERED_STATES = (
    ("uni", "Unet", "Dreaming", "Tavallisen unen aikainen kokemuksellisuus ja neurofysiologia."),
    ("selkouni", "Selkouni", "Lucid dreaming", "Uni, jonka aikana nukkuja tunnistaa näkevänsä unta."),
    ("meditaatio", "Meditaatio", "Meditation", "Tarkkaavuuden, kehotietoisuuden ja kokemuksen muutoksia tutkivat menetelmät."),
    ("aistideprivaatio", "Aistiärsykkeiden vähentäminen", "Sensory deprivation", "Ympäristön ärsykkeiden vähentämisen kokemukselliset ja fysiologiset vaikutukset."),
    ("hypnoosi", "Hypnoosi", "Hypnosis", "Suggestiota, huomiota ja kokemusta koskeva tutkimusalue."),
    ("dissosiaatio", "Dissosiaatio", "Dissociation", "Kokemuksen, muistin tai minuuden jatkuvuuden muutoksiin liittyvä kuvaileva käsite."),
    ("depersonalisaatio", "Depersonalisaatio", "Depersonalization", "Kokemus etäisyydestä omaan itseen; voi olla myös kuormittava oire."),
    ("derealisaatio", "Derealisaatio", "Derealization", "Ympäristön epätodelliseksi kokeminen; voi olla myös kuormittava oire."),
    ("mystinen-kokemus", "Mystiseksi koettu tila", "Mystical-type experience", "Subjektiivisesti merkittäväksi tai ykseydeksi koettu tila, jonka tulkintoja tutkitaan erikseen."),
    ("flow", "Flow-tila", "Flow", "Keskittynyt, toimintaan uppoutunut kokemustila."),
    ("hallusinaatio", "Hallusinaatiot", "Hallucination", "Aistimukselta tuntuva kokemus ilman vastaavaa ulkoista ärsykettä."),
    ("synestesia", "Synestesia", "Synesthesia", "Aistipiirteiden keskinäisiä yhteyksiä kuvaava ilmiö."),
)

SUBSTANCE_FAMILIES = (
    ("serotonergiset-psykedeelit", "Serotonergiset psykedeelit", "serotonergic psychedelics"),
    ("dissosiatiivit", "Dissosiatiivit", "dissociatives"),
    ("entaktogeenit", "Entaktogeenit", "entactogens"),
    ("kannabinoidit", "Kannabinoidit", "cannabinoids"),
    ("stimulantit", "Stimulantit", "stimulants"),
    ("depressantit", "Keskushermostoa lamaavat aineet", "depressants"),
    ("opioidit", "Opioidit", "opioids"),
    ("deliriantit", "Deliriantit", "deliriants"),
    ("inhalantit", "Inhaloitavat aineet", "inhalants"),
    ("uudet-tutkimusaineet", "Uudet psykoaktiiviset aineet", "new psychoactive substances"),
    ("laakkeet", "Psyykeen vaikuttavat lääkkeet", "psychoactive medicines"),
    ("kasvit-ja-sienet", "Psykoaktiiviset kasvit ja sienet", "psychoactive plants and fungi"),
    ("atyyppiset-psykedeelit", "Atyyppiset hallusinogeenit", "atypical hallucinogens"),
)

# Nonexhaustive first metadata seeds. No routes, concentrations, doses,
# synthesis, procurement, use protocols or instructions.
SUBSTANCES = (
    ("lsd", "LSD", "serotonergiset-psykedeelit"),
    ("psilosybiini", "Psilosybiini", "serotonergiset-psykedeelit"),
    ("dmt", "DMT", "serotonergiset-psykedeelit"),
    ("meskaliini", "Meskaliini", "serotonergiset-psykedeelit"),
    ("ketamiini", "Ketamiini", "dissosiatiivit"),
    ("pcp", "PCP", "dissosiatiivit"),
    ("mdma", "MDMA", "entaktogeenit"),
    ("tetrahydrokannabinoli", "THC", "kannabinoidit"),
    ("kannabidioli", "CBD", "kannabinoidit"),
    ("amfetamiini", "Amfetamiini", "stimulantit"),
    ("metamfetamiini", "Metamfetamiini", "stimulantit"),
    ("kokaiini", "Kokaiini", "stimulantit"),
    ("kofeiini", "Kofeiini", "stimulantit"),
    ("etanoli", "Etanoli", "depressantit"),
    ("alpratsolaami", "Alpratsolaami", "depressantit"),
    ("pregabaliini", "Pregabaliini", "laakkeet"),
    ("tramadoli", "Tramadoli", "opioidit"),
    ("morfiini", "Morfiini", "opioidit"),
    ("nikotiini", "Nikotiini", "stimulantit"),
    ("ibogaiini", "Ibogaiini", "atyyppiset-psykedeelit"),
    ("salvinoriini-a", "Salvinoriini A", "atyyppiset-psykedeelit"),
    ("muskimoli", "Muskimoli", "kasvit-ja-sienet"),
)

# Curated identity links for EXACT external page titles. Do not equate
# salts, stereo-isomers, derivatives or broad plant categories to a chemical.
PSYCHONAUTWIKI_EXACT_IDENTITIES = {
    "LSD": "lsd", "Ketamine": "ketamiini",
    "MDMA": "mdma", "DMT": "dmt", "Mescaline": "meskaliini",
    "Psilocybin": "psilosybiini", "Cannabidiol": "kannabidioli",
    "Ethanol": "etanoli", "Pregabalin": "pregabaliini",
    "Tramadol": "tramadoli", "Caffeine": "kofeiini",
    "Nicotine": "nikotiini", "Morphine": "morfiini",
    "Cocaine": "kokaiini", "Amphetamine": "amfetamiini",
    "Methamphetamine": "metamfetamiini",
    "Ibogaine": "ibogaiini", "Salvinorin A": "salvinoriini-a",
    "Muscimol": "muskimoli",
}

# Cross-domain junctions are hypotheses for literature review, not outcomes.
CROSS_DISCIPLINE_LENSES = (
    "neurotiede", "farmakologia", "psykologia", "psykiatria",
    "fenomenologia", "antropologia", "kulttuurihistoria",
    "jungilainen-analyysi", "filosofia", "tutkimusetiikka",
    "kognitiotiede", "mitattavuus", "kliininen-turvallisuus",
    "oikeudellinen-tilanne", "kirjallisuushistoria", "taiteet",
)

# Existing canonical 9*8 roles gain context LENSES only. Permissions
# and identity are never modified.
COUNCIL_RING_LENSES = {
    1: ("kielitiede", "kokemuskerronnan-kritiikki", "fenomenologia"),
    2: ("merkityksenmuodostus", "taiteet", "kulttuurinen-tulkinta"),
    3: ("kontekstimuisti", "historia", "jungilainen-analyysi"),
    4: ("tutkimusresurssit", "aineistonhallinta", "metodologinen-auditointi"),
    5: ("psykologinen-turvallisuus", "kliininen-tutkimus", "epavarmuus"),
    6: ("neurotiede", "hypoteesit", "tilastotiede"),
    7: ("rajapinnat", "biosignaalit", "tietosuoja"),
    8: ("lahdekritiikki", "etiikka", "vastavaitteet"),
    9: ("synteesi", "jungilainen-analyysi", "tutkimusrajaukset"),
}

# Research references selected as public bibliographic starting points, not
# abstract/fulltext copies or medical treatment recommendations.
RESEARCH_LEADS = (
    {
        "id": "niaf039", "title_fi": "Jungin arkkityyppien ja psykedeelikokemusten neuropsykologinen tarkastelu",
        "title_original": "Eigenmodes of the deep unconscious: the neuropsychology of Jungian archetypes and psychedelic experience",
        "year": 2025, "uri": "https://doi.org/10.1093/nc/niaf039",
        "source": "pubmed", "evidence": "tutkimusviite",
        "limitations": "Teoreettinen ja synteettinen tutkimus; hypoteesit eivät osoita universaalien arkkityyppien neurobiologista olemassaoloa.",
        "topics": ("jung-arkkityyppi", "jung-kollektiivinen", "mystinen-kokemus"),
    },
    {
        "id": "jung-affective-2026", "title_fi": "Affektiivinen neurotiede, jungilainen minuus ja arkkityypit",
        "title_original": "Affective Neuroscience: Implications for the Jungian Self and Archetypes",
        "year": 2026, "uri": "https://doi.org/10.1111/1468-5922.70086",
        "source": "pubmed", "evidence": "tutkimusviite",
        "limitations": "Käsitteellinen yhdistäminen; arkkityyppien operationalisointi on edelleen kiistanalainen.",
        "topics": ("jung-minuus", "jung-arkkityyppi"),
    },
    {
        "id": "bmj-psychedelic-2026", "title_fi": "Psykedeelisen lääketieteen mekanismit, näyttö ja kliinisen toteutuksen haasteet",
        "title_original": "Psychedelic medicine: mechanisms, evidence, and translation to practice",
        "year": 2026, "uri": "https://www.bmj.com/content/392/bmj-2024-081723",
        "source": "pubmed", "evidence": "tutkimusviite",
        "limitations": "Tieteellinen yleiskatsaus; tuloksia ei voi yleistää kontrolloimattomaan käyttöön.",
        "topics": ("serotonergiset-psykedeelit", "neurotiede"),
    },
    {
        "id": "review-mdma-2026", "title_fi": "MDMA-avusteista PTSD-hoitoa koskeva päivittyvä systemaattinen katsaus",
        "title_original": "A living systematic review, meta-analysis, and open data resource of trials of MDMA-assisted therapy for PTSD",
        "year": 2026, "uri": "https://pubmed.ncbi.nlm.nih.gov/42860436/",
        "source": "pubmed", "evidence": "tutkimusviite",
        "limitations": "Kliinisten tutkimusten asetelmat, odotusvaikutukset ja riippumattomuus on arvioitava erikseen.",
        "topics": ("mdma", "tutkimusetiikka"),
    },
)

def blueprint() -> dict:
    return {
        "kind": VERSION,
        "public_sources": list(SOURCES),
        "jung_concepts": len(JUNG_CONCEPTS),
        "non_drug_state_concepts": len(ALTERED_STATES),
        "substance_families": len(SUBSTANCE_FAMILIES),
        "initial_named_substances": len(SUBSTANCES),
        "original_finnish_summaries_only": True,
        "sources_full_mirrored": False,
        "erowid_fulltext_or_experience_mining": False,
        "psychiatric_diagnosis_or_treatment": False,
        "controlled_dose_or_production_instructions": False,
        "council_member_coverage": 72,
        "council_ring_lenses": COUNCIL_RING_LENSES,
        "research_leads": len(RESEARCH_LEADS),
        "user_private_journal_collected": False,
        "memory_write": False,
        "model_api_calls": 0,
    }
