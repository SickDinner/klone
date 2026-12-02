"""KLONE Varjokerros / Satukomitea: independent fictional home simulation.

Only externally supplied, bounded, MANUALLY WHITELISTED, non-sensitive
public event summaries. Characters are fictional. They cannot read
KLONE logs/Memory Core, execute tools, schedule jobs or change governance.
All actions are deterministic text-only sandbox simulations.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
import re

KIND = "klone-shadow-home-sandbox-v1"
SCENE_EVENTS = {
    "quiet": "Hiljainen ilta virtuaalikodissa",
    "golden_shelf_updated": "Kultakantisen hyllyn uusi teos",
    "knowledge_atlas_indexed": "Tietokirjastoon ilmestynyt julkinen lähde",
    "narco_goatia_indexed": "Narco Goatian uusi lähdeviite",
    "research_review_completed": "Tutkimusmerkintä tarkistettu",
    "creative_draft_created": "Uusi luova luonnos",
}
ROOMS = (
    {"id": "korppitorni", "name": "Korpin torni",
     "purpose": "Nokin tilannehuomiot ja ilkikuriset kommentit"},
    {"id": "aapissali", "name": "Aapissali",
     "purpose": "Aapiskukon selitykset ja kirjaston käsitteet"},
    {"id": "pollonullakko", "name": "Pöllön ullakko",
     "purpose": "Epävarmuuksien, symbolien ja kysymysten tarkastelu"},
    {"id": "satulaboratorio", "name": "Satulaboratorio",
     "purpose": "Keskinäisten keskustelujen, kiistojen ja humorististen skenaarioiden kokeet"},
    {"id": "varjopiha", "name": "Varjopiha",
     "purpose": "Virtuaalilemmikkien lepo ja simuloitu leikki"},
)
CAST = (
    {
        "id": "noki", "name": "Noki",
        "species": "kuvitteellinen pohjoinen korppihenki",
        "symbol": "🐦‍⬛", "archetype": "kujeilija ja sanansaattaja",
        "home": "korppitorni", "voice": "napakka, nokkela, ironinen",
        "visual_style": "retropikselitaide; hiilenmusta korppi, hopeinen hehku",
        "mission": "kertoo uusista julkisista Atlas-havainnoista ja esittää oivaltavan kysymyksen",
        "autonomous_execution": False, "can_override_klone": False,
    },
    {
        "id": "aapiskukko", "name": "Aapiskukko",
        "species": "kuvitteellinen puhuva aapiskukko",
        "symbol": "🐓", "archetype": "pedantti opettaja ja tiedon järjestelijä",
        "home": "aapissali", "voice": "ponnekas, pilkuntarkka, kuivahuumorinen",
        "visual_style": "satukirjamainen pikselikukko, suuri silmälasipari ja liivi",
        "mission": "vaatii määritelmiä, käsitteiden erottelua ja tekstien lähteiden merkitsemistä",
        "autonomous_execution": False, "can_override_klone": False,
    },
    {
        "id": "pollo", "name": "Pöllö",
        "species": "kuvitteellinen tarkkaileva pöllö",
        "symbol": "🦉", "archetype": "epäilevä tarkkailija ja filosofinen haastaja",
        "home": "pollonullakko", "voice": "hidas, ajattelevainen, hilpeän skeptinen",
        "visual_style": "retrokuvituksen harmaa pöllö, tähtikuvioinen viitta",
        "mission": "erottaa tulkinnan ja todistusaineiston sekä esittää vastahypoteesin",
        "autonomous_execution": False, "can_override_klone": False,
    },
    {
        "id": "kipina", "name": "Kipinä",
        "species": "alkuperäinen fiktiivinen satulaboratorion kapinahahmo",
        "symbol": "✨", "archetype": "vastarannankiiski ja luova provokaattori",
        "home": "satulaboratorio", "voice": "uhmakas, nokkela, mutta vaaraton",
        "visual_style": "pieni sähkökipinä hattureunuksen alla, originaali siluetti",
        "mission": "kyseenalaistaa ryhmän rutiinit ja kehittää harmittomia vitsejä virtuaalimaailmaan",
        "autonomous_execution": False, "can_override_klone": False,
        "not_a_copy_of_existing_film_character": True,
    },
)

# Manually authored original and benign in-world dialogues.
DIALOGUE = {
    "quiet": (
        ("noki", "Taas yksi hiljainen ilta. Jopa kummitukset ovat aloittaneet arkistoinnin."),
        ("aapiskukko", "Korjaan: tilastollisesti vähäpuheinen ilta, ei kuollut ilmapiiri."),
        ("pollo", "Ehkä hiljaisuuskin on havainto. Tai olen vain unohtanut käynnistää kuuloni."),
        ("kipina", "Vaihdoin satulaboratorion kyltin: Kaaos suljettu siivouksen vuoksi."),
    ),
    "golden_shelf_updated": (
        ("noki", "Kultakanteen kilahti uusi tähtikappale. Nyt hyllyt vaativat arvovaltansa!"),
        ("aapiskukko", "Valittu perusteos tarkoittaa läheistä teosta, ei automaattista totuuden kruunausta."),
        ("pollo", "Miksi juuri tämä teos koskettaa? Kysymys voi olla arvokkaampi kuin yksikään luokitus."),
        ("kipina", "Ehdotan hyllyjen välistä aarrejahtia. Palkinto: toinen kirjanmerkki."),
    ),
    "knowledge_atlas_indexed": (
        ("noki", "Uusi tietolähde havaittu. Älä huoli, en nokkinut sen DOI-tunnusta."),
        ("aapiskukko", "Onko alkuperä ja versio varmasti merkitty? Kanteen ei luoteta pelkän kullan vuoksi."),
        ("pollo", "Onko tieto vahvistettu vai vain hakemistoon poimittu? Sama linnunlaulu, eri väite."),
        ("kipina", "Lähteen arviointilomake sai kolme tähteä. Tähtitaivas sai lausuntopyynnön."),
    ),
    "narco_goatia_indexed": (
        ("noki", "Narco Goatian karttaan ilmestyi uusi viite. Varjot kiittävät, mutta näyttöä ei vielä ole."),
        ("aapiskukko", "Kokemuskertomus, hypoteesi ja kontrolloitu tutkimus: kolme eri lokeroa!"),
        ("pollo", "Jungin symboli voi valaista tulkintaa, mutta ei korvaa aivojen mittausta."),
        ("kipina", "Kutsuin unihiekan tarkastukseen. Se vaati mahdollisuuden tehdä vastaväitteen."),
    ),
    "research_review_completed": (
        ("noki", "Katselmointi on valmis. Korpin vastaväite on merkitty tekijänoikeudellisesti alkuperäiseksi."),
        ("aapiskukko", "Näytön rajaukset kuuluvat otsikon viereen, eivät maton alle."),
        ("pollo", "Jäljelle jäävä epävarmuus on tutkimuksen ystävä, ei vihollinen."),
        ("kipina", "Julistin kysymysmerkin päivän sankariksi. Huutomerkki protestoi."),
    ),
    "creative_draft_created": (
        ("noki", "Uusi luonnos! Varo, Aapiskukko yrittää jo numeroida säkeistöt."),
        ("aapiskukko", "Vain siksi, ettei kertosäe eksy toiselle puolelle paperia."),
        ("pollo", "Entä mikä on teoksen toistuva motiivi? Älkää vastatko, että höyhen."),
        ("kipina", "Järjestin varjopihan taidenäyttelyn. Teos: kehystetty tyhjä kehys."),
    ),
}
RELATIONS = (
    {"pair": ["noki", "aapiskukko"],
     "theme": "kujeilun ja täsmällisyyden ikuinen sanailu",
     "friction": "matalan riskin kuvitteellinen kiista"},
    {"pair": ["aapiskukko", "pollo"],
     "theme": "määritelmät vastaan ymmärtävä epäröinti",
     "friction": "eri tulkintatasojen vertailu"},
    {"pair": ["noki", "kipina"],
     "theme": "nokkeluuden ja kapinallisen improvisaation duetot",
     "friction": "virtuaalisen laboratorion turvalliset jekkuilut"},
    {"pair": ["pollo", "kipina"],
     "theme": "filosofinen kysymys vastaan arvaamaton idea",
     "friction": "leikillinen vastahypoteesi"},
)
MAX_TICK = 100_000
TOPIC = re.compile(r"^[^\x00-\x1f]{0,100}\Z")

class ShadowError(ValueError):
    pass


def blueprint():
    return {
        "kind": KIND,
        "layer": "read_only_fictional_overlay",
        "characters": [dict(x) for x in CAST],
        "virtual_home_rooms": [dict(x) for x in ROOMS],
        "group_relationships": [dict(x) for x in RELATIONS],
        "allowed_public_event_types": SCENE_EVENTS,
        "privacy_policy": {
            "no_private_core_memory_access": True,
            "no_raw_event_log_access": True,
            "no_cross_session_tracking": True,
            "no_covert_personality_profile": True,
            "no_real_world_pranks_or_actions": True,
            "no_llm_api_calls": True,
            "no_tool_execution": True,
            "no_database_writes": True,
            "no_spoofing_living_beings": True,
            "all_characters_labeled_fictional": True,
            "event_input": "owner_supplied_allowlisted_summary_only",
        },
        "planned_future_features_not_implemented": (
            "separate consented event broadcaster", "animated pixel sprites",
            "voluntary text-to-speech for original voices",
            "persistent virtual pet state in separate sandbox DB",
            "sandbox group-dialogue evaluation and disagreement metrics",
        ),
    }


def _digest(obj):
    s = json.dumps(obj, sort_keys=True, ensure_ascii=False,
                   separators=(",", ":"), allow_nan=False)
    return sha256(s.encode("utf-8")).hexdigest()


def scene(*, event="quiet", tick=0, topic=""):
    if event not in SCENE_EVENTS:
        raise ShadowError("only an explicitly allowlisted synthetic event is accepted")
    if type(tick) is not int or tick < 0 or tick > MAX_TICK:
        raise ShadowError("invalid bounded virtual clock")
    if type(topic) is not str or not TOPIC.fullmatch(topic):
        raise ShadowError("invalid topic; no raw events or multiline logs")
    if any(x in topic.casefold() for x in (
        "api_key", "authorization", "password", "bearer ", "secret:",
        "sessionid", "cookie:", "potilastieto"
    )):
        raise ShadowError("secrets and sensitive personal data cannot reach sandbox")
    # Manual synthetic scenarios only; no live feed to private system state.
    # Tick affects in-world poses, but not a persistent memory or background task.
    rooms = [dict(x) for x in ROOMS]
    mood = ("utelias", "leikkisä", "filosofinen", "rauhallinen")[(tick // 2) % 4]
    dialogue = [
        {"turn": i + 1, "speaker_id": member_id,
         "speaker_name": next(x["name"] for x in CAST if x["id"] == member_id),
         "utterance": utterance,
         "is_fictional": True, "can_execute_action": False}
        for i, (member_id, utterance) in enumerate(DIALOGUE[event])
    ]
    state = {
        "kind": "klone-shadow-scene-v1",
        "event": event, "public_event_summary": SCENE_EVENTS[event],
        "topic_label": topic[:100], "virtual_tick": tick,
        "virtual_mood": mood,
        "virtual_home": rooms,
        "characters": [{
            "id": character["id"],
            "name": character["name"],
            "symbol": character["symbol"],
            "room": character["home"],
            "pose": ("idle", "blink", "wander", "ponder")[
                (tick + i) % 4
            ],
            "simulated": True,
        } for i, character in enumerate(CAST)],
        "group_dialogue": dialogue,
        "hypothesis_not_diagnosis": True,
        "narrative_is_original_fiction": True,
        "real_world_pranks_executed": 0,
        "observed_private_events": 0,
        "spontaneous_background_activity": False,
        "agent_tool_calls": 0,
        "model_api_calls": 0,
        "core_memory_reads": 0,
        "core_memory_writes": 0,
        "hypervisor_changes": 0,
    }
    state["deterministic_replay_sha256"] = _digest(state)
    return state


def dialogue_metrics(result):
    if result.get("kind") != "klone-shadow-scene-v1":
        raise ShadowError("requires validated shadow scene")
    d = result["group_dialogue"]
    return {
        "turns": len(d), "distinct_personas": len({
            x["speaker_id"] for x in d
        }),
        "fiction_marked_on_each_turn": all(x["is_fictional"] for x in d),
        "replay_digest": result["deterministic_replay_sha256"],
        "independent_ai_agents": False,
        "conflict_is_storytelling_not_evidence": True,
        "hidden_profiler": False, "model_api_calls": 0,
        "core_memory_write": False,
    }


def main(argv=None):
    p = argparse.ArgumentParser(description="KLONE Satukomitea - fiktiivinen Varjokerros")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("plan")
    sub.add_parser("cast")
    s = sub.add_parser("scene")
    s.add_argument("--event", choices=tuple(SCENE_EVENTS), default="quiet")
    s.add_argument("--tick", type=int, default=0)
    s.add_argument("--topic", default="")
    args = p.parse_args(argv)
    try:
        if args.cmd == "plan":
            answer = blueprint()
        elif args.cmd == "cast":
            answer = {"characters": [dict(x) for x in CAST], "model_api_calls": 0}
        else:
            answer = scene(event=args.event, tick=args.tick, topic=args.topic)
        print(json.dumps(answer, ensure_ascii=False, indent=2))
    except ShadowError as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
