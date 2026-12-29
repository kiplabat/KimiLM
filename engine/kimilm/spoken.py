"""What a spoken sentence asks for, without a model (2.63.0).

A small model on a laptop reads ten to a hundred tokens a second: "turn it down" must not wait for that. So a sentence
goes through these, cheapest first; only what is left reaches a model (live.Session.handle):

  is_stop      "stop", "Kimi, stop it", "can you just stop", "let's stop there", and what the ear makes of them
  understand   a request that means one thing: volume, brightness, an app, a game, a file, the weather, a search, the
               calendar, usage, the model … → the tool and its arguments. The tool runs at once (Turn.run_spoken)
  Moves        how a request was carried out by the model the last time: the same words go straight to the same tool
  attention    is this said to Kimi at all? "yes", "no" (a cough, a radio, two people talking), or "ask"
  shortlist    for the model: the few tools, of all there are, that fit the words, one line each

`understand` must not guess: a sentence it is not sure of is None, and the model takes it."""
import json
import re
from dataclasses import dataclass, field

from .diary import DAYS, moment, recase
from .voice_worker import AGREE, NAME, words

NAMED = re.compile(rf"^\W*(?:(?:hey|hi|ok|okay|no|yes|so|and|but|please|well|oh)\W+)?(?:{NAME}|kiwi|kimi)(?:'s)?\b[\s,.!?:;-]*", re.I)


def called(text):
    """(whether it begins with Kimi's name, the rest): "Kimmy, turn it down" is for Kimi, whoever else is in the room."""
    m = NAMED.match(text or "")
    if not m:                                            # "Kimi, find my thesis" was heard as "He may find my thesis"
        near = re.match(r"^\W*(?:he may|key me|keep me|kim may|kim me|can me|kid me)\b[\s,.]*(?=\w)", text or "", re.I)
        m = near if near and (ORDER.match(text[near.end():]) or QUESTION.match(text[near.end():])) else None
    return (True, text[m.end():]) if m else (False, text or "")


# ------------------------------------------------------------------------------------------------- stop
LEAD = r"(?:(?:no|hey|ok|okay|oh|please|just|can|could|will|would|you|i|said|say|told|to|should|must|need|want|let|let's|lets|us|now|right|well|actually|and|so|be)\s+)*"
STOP = re.compile(LEAD + r"(?:stop(?:ping|ped)?|enough|quit it|cut it out|shut up|be quiet|quiet|silence|hush|never ?mind|cancel|cancel (?:it|that|this)|hold on|hang on|wait|pause|"
                  r"no no(?: no)*|one moment|one second|just a (?:second|moment|minute|sec)|give me a (?:second|moment|minute)|forget (?:it|that|about it)|leave it|drop it)"
                  r"(?:\s+(?:it|that|there|this|now|here|talking|speaking|thinking|working|everything|all of it|right|please|already|for now|stop|a (?:second|moment|minute|sec)|"
                  r"what you're doing|what you are doing|kimi|kimmy|thanks|thank you|then|yourself|answering|reading))*", re.I)
LET_ON = re.compile(r"\b(?:wait|hold on|hang on|one moment|one second|a (?:second|moment|minute|sec)|pause)\b", re.I)


def is_stop(text, named=False):
    """None, "stop" (end the work) or "wait" (be quiet; the work goes on)."""
    was, rest = called(text)
    t = " ".join(words(rest))
    if not t:
        return None
    if re.fullmatch(r"(?:it )?(?:top|stops?|stopped|tops|shop|stock)(?: it)?", t) and (was or named or t.startswith("stop")):       # "Kimmy's top"
        return "stop"
    if STOP.fullmatch(t):
        return "wait" if LET_ON.search(t) and "stop" not in t and "cancel" not in t else "stop"
    if re.search(r"\b(?:responding|respond|listen|listening|react|reacting)\b.*\bstop(?:ping)?$", t):        # "you should be responding to stopping"
        return "stop"
    return None


# ------------------------------------------------------------------------------------------------- numbers and wrapping
ONES = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split())}
TENS = {w: 10 * i for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)}


def digits(t):
    """Number words as digits: "to sixty five percent" → "to 65 percent"."""
    t = re.sub(rf"\b({'|'.join(TENS)})[ -]({'|'.join(list(ONES)[1:10])})\b", lambda m: str(TENS[m[1]] + ONES[m[2]]), t)
    t = re.sub(r"\b(?:a|one) hundred\b", "100", t)
    return re.sub(rf"\b({'|'.join([*TENS, *list(ONES)[2:]])})\b", lambda m: str(TENS.get(m[1], ONES.get(m[1]))), t)


POLITE = re.compile(r"^(?:(?:um|uh|ah|er|erm|hmm|oh|ok|okay|so|and|then|now|well|actually|alright|all right|please|just|hey|cool|great|yes|yeah|no|go ahead and|kindly|also|"
                    r"can you|could you|would you|will you|can we|could we|i want you to|i need you to|i'd like you to|i would like you to|i'd want you to|you should|you can|"
                    r"i'd like to|i would like to|i want to|i need to|help me|try to|let's|let us|do me a favou?r and|quickly|maybe|for me|you to|i said)\s+)+(?=\w)")
AFTER = re.compile(r"(?:\s+(?:please|kimi|kimmy|for me|thanks|thank you|now|right now|again|okay|ok|will you|would you|if you can|a little bit please))+$")


def plain(text):
    """The sentence without politeness: "Could you please turn it down for me?" → "turn it down"."""
    t = " ".join(words(called(text)[1]))
    for _ in range(3):
        t = AFTER.sub("", POLITE.sub("", t))
    return t


@dataclass
class Do:
    tool: str
    args: dict = field(default_factory=dict)
    answer: bool = False             # the model reads the result and answers (a search); else the result is what is said
    slot: str = ""                   # when the tool asks "Which one?", the next words fill this argument
    direct: bool = False             # so quick and harmless that it is done even while something else is worked on


LATER = re.compile(r"\b(?:every|each|daily|weekly|whenever|when(?:ever)? (?:i|the|it|my|a|someone)|remind|if (?:the|it|i|my)|unless|after (?:the|i|that)|until|schedule)\b")
ASKS = re.compile(r"^(?:why|how|what|who|when|where|explain|tell|is|are|was|does|do|did|write|describe|should|which)\b")
UP = r"up|raise|increase|louder|higher|brighter|more|boost"
DOWN = r"down|lower|decrease|reduce|quieter|softer|dimmer|dim|darker|less"


def amount(t, small=5, usual=10, much=25):
    """(percent, change) said in a sentence about more, less, or so much of something."""
    if re.search(r"\b(?:max|maximum|full|fully|highest|loudest|brightest|all the way up)\b", t):
        return 100, None
    if re.search(r"\b(?:min|minimum|lowest|dimmest|all the way down)\b", t):
        return 5, None
    if re.search(r"\bhalf(?:way)?\b", t):
        return 50, None
    n = re.search(r"\b(\d{1,3})\b", t)
    up, down = re.search(rf"\b(?:{UP})\b", t), re.search(rf"\b(?:{DOWN})\b", t)
    if n and int(n[1]) <= 100 and not re.search(rf"\bby (?:about )?{n[1]}\b", t):
        return int(n[1]), None
    if up or down:
        step = int(n[1]) if n and int(n[1]) <= 100 else small if re.search(r"\b(?:bit|little|slightly|touch|tad)\b", t) else much if re.search(r"\b(?:lot|much|way)\b", t) else usual
        return None, step if up and not (down and down.start() < up.start()) else -step
    return None, None


def seconds_of(t):
    m = re.search(r"\b(?:(\d{1,3})|a|an|half a|one)[ -](second|minute)", t)
    if not m:
        return None
    n = int(m[1]) if m[1] else 0.5 if "half" in m[0] else 1
    return int(n * (60 if m[2] == "minute" else 1))


SCREEN = r"(?:(?:on|of|for) )?(?:the |my |both |all )*(?P<s>[a-z0-9 ]+?)(?: screen| display| monitor)?s?"
PLACE = re.compile(r"\b(?:in|at|for|like in|of)\s+(?!(?:the )?(?:next|coming|moment|morning|evening|afternoon|week|today|tomorrow|tonight|now)\b)([a-z][a-z' ]{1,40}?)"
                   r"(?=\s+(?:today|tomorrow|tonight|now|right now|this|next|like|at the moment|for the|on)\b|$)")
WORK = r"(?:meeting|call|appointment|event|lunch|dinner|breakfast|interview|session|review|reminder|visit|class|lecture|party|standup|stand up|sync|workshop|date)"
MODEL = r"(?:model|\d+(?:\.\d+)? ?(?:b|billion|bee)\b|\b(?:qwen|quan|quen|gemma|jemma|llama|mistral|phi)\b)"


def understand(text, page="", game=False, before="", place="", programs=None):
    """Do(...) or None. page: what the window shows; game: a KimiLM game is open; before: the tool used last;
    place: where the user asked the weather for last; programs(words): is there an app, a game or a folder called so?"""
    raw = called(text)[1].strip()
    t = digits(plain(raw))
    n = len(t.split())
    if not t or n > 26:
        return None
    later = LATER.search(t)
    asks = ASKS.match(t)

    # --- a game that is open: moves
    if game and n <= 6:
        from .tools.computer import KEYS
        moves = re.sub(r"\b(?:go|move|turn|press|hit|push|steer|to|the|and|then|key|button|a|bit|now|quick|quickly)\b", " ", t).split()
        if moves and all(m in KEYS for m in moves) and moves != ["back"]:
            return Do("game_control", {"moves": " ".join(moves)}, direct=True)

    # --- sound
    if not later and n <= 12:
        if re.fullmatch(r"(?:un ?mute|turn (?:the )?(?:sound|volume|audio) (?:back )?on|(?:sound|volume|audio) (?:back )?on)(?: (?:the |my )?(?:sound|volume|audio|speakers?|computer|laptop|everything|it|system))?", t):
            return Do("sound_volume", {"mute": False}, direct=True)
        if re.fullmatch(r"(?:mute|silence)(?: (?:the |my )?(?:sound|volume|audio|speakers?|computer|laptop|everything|it|system|music))?|turn (?:the )?(?:sound|volume|audio) off|(?:sound|volume) off", t):
            return Do("sound_volume", {"mute": True}, direct=True)
        about = re.search(r"\b(?:volume|sound|loud(?:er|ness)?|quieter|softer|audio|speakers?)\b", t)
        if about and not (asks and not re.match(r"(?:is|it's) (?:too|so)", t)) and not re.search(r"\b(?:file|record|podcast|model|voice|music for|make (?:me )?a|page|open)\b", t):
            if re.search(r"\btoo (?:loud|high)\b", t):
                return Do("sound_volume", {"change": -15}, direct=True)
            if re.search(r"\btoo (?:quiet|low|soft)\b", t):
                return Do("sound_volume", {"change": 15}, direct=True)
            p, c = amount(t)
            if p is not None or c is not None:
                out = re.search(r"\b(?:on|of|for) (?:the |my )?((?:[a-z0-9]+ )?(?:headphones?|headset|earphones?|earbuds|speakers?|monitor|tv|hdmi))\b", t)
                return Do("sound_volume", {**({"percent": p} if p is not None else {"change": c}), **({"output": out[1]} if out else {})}, direct=True)
        if re.fullmatch(r"(?:i can't|i can not|i cannot|can't) hear (?:you|it|anything)(?: well| properly)?", t):
            return Do("sound_volume", {"change": 20}, direct=True)
        if before == "sound_volume" and re.fullmatch(rf"(?:a (?:little bit|bit|little) )?(?:{UP}|{DOWN})(?: (?:a (?:bit|little)|more|still))*|(?:turn|bring) it (?:up|down)(?: a (?:little bit|bit|little|lot))?(?: more)?", t):
            return Do("sound_volume", {"change": amount(t)[1]}, direct=True)
        if re.fullmatch(r"turn it (?:up|down)(?: a (?:little bit|bit|little|lot))?(?: more)?", t) and before != "screen_brightness":
            return Do("sound_volume", {"change": amount(t)[1]}, direct=True)

        # --- screens
        about = re.search(r"\b(?:brightness|bright(?:er)?|dim(?:mer)?|darker)\b", t)
        if (about and not asks and not re.search(r"\b(?:picture|image|photo|logo|theme|page|colou?r|make (?:me )?a)\b", t)) or re.fullmatch(r"(?:it's|it is|the screen is) too (?:bright|dark|dim)", t):
            if re.search(r"\btoo bright\b", t):
                p, c = None, -20
            elif re.search(r"\btoo (?:dark|dim)\b", t):
                p, c = None, 20
            else:
                p, c = amount(t.replace("brightness", " "), 10, 15, 30)
            if p is not None or c is not None:
                rest = re.sub(rf"\b(?:set|put|make|turn|change|adjust|bring|{UP}|{DOWN}|brightness|bright|brightest|dimmest|to|by|about|at|percent|a|bit|little|lot|the|my|it|its|of|on|for|is|too|screen's|full|max|"
                              r"maximum|minimum|half|way|halfway|\d+|slightly|and|highest|lowest|all the way|it's|dark|please)\b", " ", t)
                rest = " ".join(rest.split())
                rest = "all" if re.search(r"\b(?:all|both|every|screens|monitors|displays)\b", t) and "all the way" not in t else "" if rest in ("screen", "display", "computer", "computer screen") else rest
                return Do("screen_brightness", {**({"percent": p} if p is not None else {"change": c}), **({"screen": rest} if rest else {})}, direct=True)
        if before == "screen_brightness" and re.fullmatch(rf"(?:a (?:little bit|bit|little) )?(?:{UP}|{DOWN})(?: (?:a (?:bit|little)|more|still))*|(?:turn|bring) it (?:up|down)(?: a (?:little bit|bit|little|lot))?(?: more)?", t):
            return Do("screen_brightness", {"change": amount(t, 10, 15, 30)[1]}, direct=True)

        # --- what is being played
        m = re.fullmatch(r"(pause|resume|play|stop|next|skip|previous|continue|go back)(?: to)?(?: the| this| my| some| that| last)?(?: next| previous)?(?: (music|songs?|tracks?|video|playback|player|spotify|youtube|one))?", t)
        if m and (m[2] or m[1] in ("next", "skip", "previous", "resume")):
            return Do("media_control", {"action": "next" if "next" in t or m[1] == "skip" else "previous" if "previous" in t or m[1] == "go back" or "last" in t else {"resume": "play", "continue": "play", "stop": "pause"}.get(m[1], m[1])}, direct=True)

    # --- the calendar (before the general guard: "schedule a meeting" is not "every day at nine")
    if not re.search(r"\b(?:every|each|daily|weekly|task|run)\b", t):
        m = re.search(r"\b(?:what(?:'s| is| do i have| have i got)|do i have|have i|am i|anything|show|check|read|look at|open|see|when(?:'s| is))\b.*\b(?:calendar|agenda|diary|schedule|meetings?|appointments?|planned|free|busy)\b", t)
        if m and not re.search(r"\b(?:task|page|schedules)\b", t):
            day = re.search(rf"\b(?:today|tomorrow|tonight|(?:this|next) week|(?:on |next )?(?:{'|'.join(DAYS)}))\b", t)
            return Do("calendar_look", {"day": day[0] if day else "next" if re.search(r"\bnext\b|\bwhen\b", t) else ""}, direct=True)
        m = re.match(rf"(?:schedule|set up|set|book|add|put|create|make|arrange|plan|organi[sz]e|i have|there's|there is|i've got)\b(?: me)?(?: an?| the| my)?(?: new)?\s*(.*\b{WORK}\b.*)$", t)
        if m and not re.search(r"\b(?:notes?|minutes of|agenda for|invite|invitation|email|summary)\b", t):
            got = moment(re.sub(r"\b(?:in|to|on) (?:my|the) (?:calendar|diary|agenda)\b", " ", " ".join(words_kept(called(text)[1]))))
            if got:
                title = re.sub(r"^\W*(?:(?:can|could|would|will) you )?(?:please )?(?:(?:kimi|i want you to|i need you to) )?(?:schedule|set up|set|book|add|put|create|make|arrange|plan|organi[sz]e|i have|there's|there is|i've got)\b(?: me)?(?: an?| the| my)?(?: new)?\s*", "", got[2])
                title = re.sub(r"\s+(?:please|to|at|on|for|from|in|and)$", "", title.strip())
                who = re.search(r"\bwith (.+?)(?= about | regarding | on | at |$)", title)
                return Do("calendar_add", {"title": recase(title, raw), "when": got[0].strftime("%Y-%m-%d %H:%M") if got[1] != 0 else got[0].strftime("%Y-%m-%d"),
                                           **({"minutes": got[1]} if got[1] else {}), **({"people": recase(who[1], raw)} if who else {})}, direct=True)
            return Do("say", {"text": "When should it be? Say it again with the day and the time."}) if n <= 9 else None
        m = re.match(rf"(?:move|reschedule|shift|push|change)\s+(?:the |my )?(.*\b{WORK}\b.*?)\s+(?:to|until)\s+(.+)$", t)
        if m:
            return Do("calendar_change", {"event": m[1], "when": m[2]}, direct=True)

    if later and not re.match(r"(?:what|open|show)", t):
        return None                                      # "every morning …", "when the file arrives …": that is a task to be set up

    # --- the weather
    if re.search(r"\b(?:weather|forecast|(?:will|does|is) it (?:going to )?(?:rain|raining|snow|be (?:hot|cold|warm|sunny))|temperature outside)\b", t) and n <= 14:
        m = PLACE.search(t) or re.search(r"^(?:the )?([a-z' ]+?)(?:'s)? weather$", t)
        where = m[1].strip() if m and m[1].strip() not in ("the", "today's", "what's", "what is", "tomorrow's", "the current", "what's the", "what is the", "how's the", "check the", "show me the", "give me the", "tell me the") else ""
        where = re.sub(r"^(?:the )?(?:weather|forecast) ", "", where)
        days = 2 if "tomorrow" in t else 7 if re.search(r"\b(?:week|days)\b", t) else 1
        if where or place:
            return Do("weather", {"places": [recase(where, raw) if where else place], "days": days, "as_json": True})
        return Do("say", {"text": "For which place?", "then": {"tool": "weather", "args": {"days": days, "as_json": True}, "slot": "places"}})

    # --- how the computer is doing, what KimiLM used
    use = re.search(r"\b(?:usage|token|tokens|statistics|stats|metrics|energy use|power usage|used)\b", t)
    perf = re.search(r"\b(?:performance|how busy|processor|cpu|memory (?:is|usage|left|free)|free memory|battery|disk space|storage left|how hot|system status|how is (?:the|my|this) (?:computer|laptop|machine|system))\b", t)
    if (use or perf) and re.search(r"\b(?:give|tell|what|what's|how|how's|summar\w+|show me my|report|read|look|check|see|happening|is|break ?down)\b", t) and not re.search(r"\b(?:write|file|code|improve|why|explain|harness|calculate|compare)\b", t):
        days = 1 if "today" in t else 30 if "month" in t else 7
        return Do("computer_report", {"what": "both" if use and perf else "usage" if use else "computer", **({"days": days} if use else {})}, direct=True)
    if re.fullmatch(r"(?:.{0,24}\b)?(?:give|tell|read) me (?:a|the|an?) (?:quick |short )?summary(?: of (?:it|that|this|them))?|summari[sz]e (?:it|that|this|them|this page)", t) and (page in ("usage", "performance") or before == "computer_report"):
        return Do("computer_report", {"what": "both"}, direct=True)
    if re.fullmatch(r"(?:what (?:devices|screens|gadgets) (?:are|do i have|can you see).*|what(?:'s| is) (?:connected|plugged in|attached)(?: to (?:this|my|the) (?:computer|laptop))?)", t):
        return Do("devices", {})
    if re.fullmatch(r"(?:what (?:was|is) that (?:sound|noise)|what(?:'s| is) that (?:sound|noise)|(?:what|what else) (?:can|do) you hear(?: around me| in (?:the|this) room)?|do you hear (?:that|anything))", t):
        return Do("room_sounds", {}, direct=True)

    # --- songs and voices (2.65.0)
    if re.fullmatch(r"(?:what(?:'s| is)?|which|name|identify|recogni[sz]e|do you know|tell me|who (?:sings|is singing|plays|made))(?: (?:the|this|that|what|which|name of|is|title of))* ?(?:song|tune|track|music|singer|artist|piece|one)?(?: (?:is|'s))?(?: ?(?:this|that|it|playing|on|called|here|song|tune|track|(?:that|which) is playing|is playing|on the radio))*", t) \
            and re.search(r"\b(?:song|tune|track|music|sings|singing|playing|singer|artist)\b", t):
        return Do("what_song", {}, direct=True)
    if re.fullmatch(r"who(?:'s| is| was)? (?:talking|speaking|that|this|that talking|this speaking|there|in the room)(?: (?:now|to (?:me|you)))?|whose voice (?:is|was) (?:that|this|it)|(?:do you )?recogni[sz]e (?:that|this) voice", t):
        return Do("who_is_talking", {}, direct=True)
    if re.fullmatch(r"(?:do you )?(?:know|recogni[sz]e) (?:who i am|me|my voice)|do you remember (?:who i am|me|my voice)|who am i", t):
        return Do("who_is_talking", {"me": True}, direct=True)
    m = re.fullmatch(r"(?:remember|learn|save|know|store) (?:my|this|the|her|his)?(?: voice|voice)(?:(?: as| of| and)*(?: (?:my name is|i am|i'm|this is|it's|it is|call me))? (.+))?|(?:my name is|this is|i am|i'm) (\w+)(?: and)? (?:remember|learn) (?:my|this) voice", t)
    if m:
        name = m[1] or m[2]
        return Do("remember_voice", {"name": recase(name, raw)}, direct=True) if name else Do("say", {"text": "Whose name goes with it?", "then": {"tool": "remember_voice", "args": {}, "slot": "name"}})
    m = re.fullmatch(r"forget (.+?)(?:'s)? voices?", t)
    if m:
        return Do("forget_voice", {"name": "all" if m[1] in ("all", "every", "all the", "everyone") else recase(m[1], raw)}, direct=True)
    if re.fullmatch(r"(?:learn|scan|index|get to know) (?:all )?(?:my|the) (?:songs|music|music folder|tracks)", t):
        return Do("learn_songs", {}, direct=True)
    of = r"(?:\s+(?:of|from|in|on)\s+(?P<s>.+))?"
    sing, music = r"(?:singing|vocals?|voice|singer|words)", r"(?:tune|music|instruments?|instrumental|backing|melody|beat)"
    m = re.fullmatch(rf"(?:separate|split|isolate|extract|distinguish|tell apart|take apart|pull apart)\s+(?:the )?(?:{sing} (?:and|from) (?:the )?{music}|{music} (?:and|from) (?:the )?{sing})" + of, t)
    if m:
        return Do("split_song", {"song": recase(m["s"] or "", raw)})
    m = re.fullmatch(rf"(?:play|give me|let me hear|isolate|extract|keep)(?: me)? (?:only |just )?(?:the )?(?:({sing})|({music}))(?: only| alone)?" + of, t)
    if m and (m["s"] or "only" in t or "just" in t or "alone" in t or t.startswith(("isolate", "extract"))):
        return Do("split_song", {"song": recase(m["s"] or "", raw), "play": "singing" if m[1] else "tune"})
    m = re.fullmatch(rf"(?:remove|take out|drop|mute|without) (?:the )?(?:({sing})|({music}))" + of, t)
    if m and m[1] or (m and m["s"]):
        return Do("remix_song", {"song": recase(m["s"] or "", raw), "style": "karaoke" if m[1] else "acapella"})
    m = re.fullmatch(r"(?:make|do|give me|create)?(?: me)? ?(?:an? |the )?(?P<k>karaoke|acapella|a cappella|slowed|lofi|lo fi|dance|house|hip hop|afrobeat|afro beat|amapiano|reggae|drum and bass|8d|bass boosted?|dreamy|radio) (?:version|remix|mix|edit)" + of, t) or \
        re.fullmatch(r"(?:remix|turn|make|change)\s+(?P<s>.+?)\s+(?:into|as|in|to)(?: an?| the)?\s+(?P<k>karaoke|acapella|slowed|lofi|lo fi|dance|house|hip hop|afrobeat|afro beat|amapiano|reggae|drum and bass|8d|bass boosted?|dreamy)(?: (?:version|remix|mix|song|track|style|beat))?", t)
    if m:
        return Do("remix_song", {"song": recase(m["s"] or "", raw), "style": {"a cappella": "acapella", "lo fi": "lofi", "afro beat": "afrobeat", "bass boosted": "bass boost"}.get(m["k"], m["k"])})
    m = re.fullmatch(r"remix(?: (.+))?", t)
    if m:
        return Do("remix_song", {"song": recase(m[1] or "", raw)}, slot="style")
    if before in ("remix_song", "split_song", "what_song", "about_song"):
        m = re.fullmatch(r"(?:make it |play it |do it |now |a (?:bit|little) )*(faster|slower|higher|lower|slow it down|speed it up)(?: (?:a (?:bit|little)|still|more))*", t)
        if m:
            small = bool(re.search(r"\b(?:bit|little)\b", t))
            return Do("remix_song", {"tempo": (1.1 if small else 1.2) if m[1] in ("faster", "speed it up") else (0.92 if small else 0.85)} if m[1] not in ("higher", "lower") else {"pitch": (1 if small else 2) * (1 if m[1] == "higher" else -1)})
    m = re.fullmatch(r"(?:what|how fast)(?:'s| is)? (?:the )?(?:tempo|bpm|key|beats? per minute)" + of, t)
    if m:
        return Do("about_song", {"song": recase(m["s"] or "", raw)})
    # --- the models: what is there, load, unload, test, which is best
    m = re.fullmatch(r"(?:what|which|list|show|tell me|show me|tell me about)(?: (?:the|my|all|all the|all my))? ?(?:language )?models? ?(?:do (?:i|you|we) have|are (?:available|installed|there|here|loaded)|can you (?:see|use)|you have|i have)?(?: here| installed| available| loaded| on (?:this|my) computer)*", t)
    if m and t != "what model":
        return Do("models", {"do": "list"}, direct=True)
    m = re.fullmatch(r"unload (?:the |my )?(.+?)(?: models?)?|(?:free|clear)(?: up)? (?:the |some )?memory|unload(?: the)? models?", t)
    if m:
        return Do("models", {"do": "unload", "model": "" if not m[1] or m[1] in ("all", "all the", "every", "model", "models", "everything") else m[1]}, direct=True)
    m = re.fullmatch(r"(?:test|examine|evaluate|check)(?: (?:all|the|my|all the|all my|your))* models?(?: .*)?|(?:test|examine) (?:what )?(?:the |my |your )?models (?:are good at|can do)", t)
    if m:
        return Do("models", {"do": "test"}, direct=True)
    m = re.fullmatch(r"(?:which|what)(?:'s| is)?(?: the)? (?:model is (?:the )?best|best model|model is good|model should i use)(?: (?:for|at|to))? (.+)", t)
    if m:
        return Do("best_model", {"work": m[1]}, direct=True)
    # --- the model that answers
    if n <= 18 and re.search(MODEL, t) and (re.search(r"\b(?:use|switch|load|change|go back|want|know|need|put)\b", t)) and not re.search(r"\b(?:download|train|fine|compare|for (?:pictures|images|music)|write|control|device|train(?:ed)?)\b", t):
        m = re.search(r"\b(?:usual|default) (?:one|model)\b", t)
        want = "default" if m else (re.findall(r"(?:use|switch to|load|change to|go back to|want you to know|know|want|need|put)(?: back)?(?: to| on)? (?:the |a |your )?((?:(?!\b(?:use|load|switch|not|don't)\b).)*?" + MODEL + r"(?: \d+ ?(?:b|billion)\b)?)", t) or [""])[-1]
        if want.strip() and want.strip() not in ("model", "that model", "another model", "a model", "right model", "different model") and not re.search(r"\b(?:don't|do not|not) (?:use|load|want) (?:the |that )?" + re.escape(want), t):
            return Do("use_model", {"model": want.strip()}, direct=True)
    if re.fullmatch(r"(?:what|which) (?:language )?model (?:are you|is this|are you using|do you use|is answering|is loaded).*", t):
        return Do("which_model", {}, direct=True)

    # --- find, open, start
    m = re.fullmatch(r"(?:find|look for|search (?:for|my (?:computer|files|laptop|documents) for)|where(?:'s| is| are|'d i put| did i (?:put|save)))\s+(?:(?:the|my|a|all|any)\s+)*(?:(pdf|word|excel|spreadsheet|presentation|picture|photo|video|music)s?\s+)?(?:(?:files?|folders?|documents?)\s+)?"
                     r"(?:(?:called|named|about|with the name|on)\s+)?(.+?)(?:\s+(files?|folders?|documents?|pdf|spreadsheet|on (?:my|this|the) (?:computer|laptop)|in my (?:files|computer|documents)))?", t)
    if m and (re.search(r"\b(?:files?|folders?|documents?|pdf|spreadsheet|presentation|on (?:my|this|the) (?:computer|laptop)|in my files|my (?:computer|files|laptop|documents))\b", t)) and not re.search(r"\b(?:online|internet|web|google)\b", t):
        return Do("find_files", {"name": m[2], **({"kind": m[1] or "pdf"} if m[1] or m[3] == "pdf" else {})})
    m = re.fullmatch(r"(?:search|google|look up|look online for|search online for|browse)(?: (?:on )?(?:the )?(?:web|internet|online|google|net))?(?: for| about)?\s+(.+?)(?: (?:on|in|from) (?:the )?(?:web|internet|google|net)| online)?", t) or \
        re.fullmatch(r"(?:find|look|check)(?: out)?(?: for| up)?\s+(.+?) (?:on (?:the )?(?:web|internet|google|net)|online)", t)
    if m and not re.search(r"\b(?:files?|folder|computer|laptop|chats?|memory|calendar|documents?)\b", t):
        return Do("web_search", {"query": recase(m[1], raw), "limit": 5}, answer=True)
    if re.fullmatch(r"(?:start|play|open|launch|run|begin)(?: up)?(?: a| the| any| some| my| one of (?:my|the))?(?: video| computer)? ?games?(?: with me| for me| together)?|play(?: with me| something)|(?:i'm bored )?play a game", t):
        return Do("play_game", {}, slot="name")
    m = re.fullmatch(r"open(?: up)? (?:the |my )?(?:file|folder|document|picture|photo|pdf)s? (?:called |named )?(.+)", t)
    if m:
        return Do("open_on_computer", {"target": m[1]})
    if before == "find_files" and re.fullmatch(r"(?:open|show)(?: me)? (?:it|that|that one|the (?:first|best)(?: one)?|this)", t):
        return Do("open_on_computer", {"target": "$found"})
    m = re.fullmatch(r"(play|start|launch|open|run|begin|bring up|fire up|show me|show|go to)(?: up)?\s+(?:(?:the|my|a|this)\s+)*(.+?)(?:\s+(app|application|program|game|folder|directory|file))?", t)
    if m and not re.match(r"(?:me|some|agent|task|long|new|\w+ (?:music|podcast))\b", m[2]):
        verb, what, kind = m[1], m[2], m[3]
        if re.fullmatch(r"(?:www )?[a-z0-9-]+ (?:dot )?(?:com|org|net|io|ke|co|ai|dev)", what) and (" dot " in what or "." in raw):
            site = re.search(r"[\w-]+(?:\.[\w-]+)+(?:/\S*)?", raw)
            return Do("open_on_computer", {"target": site[0].rstrip(".") if site else what.replace(" dot ", ".")})
        if kind == "folder" or (verb != "play" and what in ("downloads", "documents", "pictures", "desktop", "home", "videos")):
            return Do("open_on_computer", {"target": what})
        if kind == "file" and verb != "play":
            return Do("open_on_computer", {"target": what})
        if kind == "game" or verb == "play":
            return Do("play_game", {"name": what}, slot="name") if kind == "game" or (programs and programs(what, True)) else None
        if n <= 7 and (kind or (programs and programs(what, False))):
            return Do("open_app", {"name": what})
    m = re.fullmatch(r"(connect|disconnect|reconnect)(?: to| from| with)?\s+(?:(?:the|my)\s+)*(.+?)", t)
    if m and n <= 8 and not re.search(r"\b(?:wi ?fi|internet|network|server|database|vpn|hotspot|account|plugin|connector|app)\b", t):
        return Do("connect_device", {"device": re.sub(r"\b(?:via |over |by )?bluetooth( device)?$", "", m[2]).strip() or "bluetooth", "connect": m[1] != "disconnect"}, slot="device")

    # --- things that are made
    m = re.fullmatch(r"(?:make|create|generate|draw|paint|give)(?: me)?\s+(?:an?|the|some)?\s*(?:new )?(?:picture|image|drawing|painting|illustration)\s+(?:of|with|showing)\s+(.+)", t) or re.fullmatch(r"draw(?: me)?\s+(.+)", t)
    if m:
        return Do("generate_image", {"prompt": recase(m[1], raw)})
    m = re.fullmatch(r"(?:make|create|generate|compose|write)(?: me)?\s+(.*\b(?:music|song|melody|tune|jingle|soundtrack)\b.*)", t)
    if m and not re.search(r"\b(?:video|lyrics|about how|playlist|list)\b", t):
        secs = seconds_of(t)
        what = re.sub(r"^(?:an?|some|the)\s+|\b(?:an?\s+)?(?:\d+|one|half a)[ -](?:second|minute)s?(?:[ -]long)?\s*|\b(?:piece|bit) of\s+|\bfor (?=music)", "", m[1]).strip()
        return Do("generate_music", {"prompt": what, **({"seconds": secs} if secs else {})})
    return None


def understand_any(text, **about):
    """The whole of it, or, when somebody thought aloud first, its last sentence."""
    got = understand(text, **about)
    if got:
        return got
    parts = [x for x in re.split(r"(?<=[.!?])\s+", str(text or "").strip()) if words(x)]
    return understand(parts[-1], **about) if len(parts) > 1 and len(words(parts[-1])) > 2 else None


def words_kept(text):
    return re.findall(r"[\w'’.:@-]+", text)


# ------------------------------------------------------------------------------------------------- the result, said
def tell(tool, args, result, ok=True):
    """A tool's result as something to say."""
    r = str(result or "").strip()
    if not ok:
        r = re.sub(r"^Error:\s*", "", r).splitlines()[0][:220] if r else ""
        return r if re.match(r"(?:There|I |No |Say|When|Which|Open|The sound|You|It )", r) else "That did not work. " + (r or "The details are on the screen.")
    if tool == "weather":
        try:
            p = json.loads(r[r.index("["): r.rindex("]") + 1])[0]
        except (ValueError, IndexError):
            return r[:300]
        if p.get("error"):
            return p["error"].split(" (")[0] + "." if "no place" in p["error"] else "The weather service does not answer right now. Is this computer online?"
        name = p["place"].split(",")[0]
        days, want = p.get("days") or [], int(args.get("days") or 0)
        near = lambda x: f"{float(x):.0f}"  # noqa: E731
        line = lambda d: f"{d['conditions']}, {near(d['low'])} to {near(d['high'])} degrees" + (f", with a {d['precipitation_chance_percent']} percent chance of rain" if (d.get("precipitation_chance_percent") or 0) >= 20 else "")  # noqa: E731
        if want == 2 and len(days) > 1:
            return f"Tomorrow in {name}: {line(days[1])}."
        out = f"In {name} it's {near(p['temperature'])} degrees, {p['conditions']}."
        if days:
            out += f" Today: {line(days[0])}."
        if want > 2:
            wet = [d for d in days[1:] if (d.get("precipitation_chance_percent") or 0) >= 50]
            out += f" The rest of the week goes from {near(min(d['low'] for d in days))} to {near(max(d['high'] for d in days))} degrees" + (f", with rain likely on {len(wet)} days." if wet else ", mostly dry.")
        return out
    if tool == "find_files":
        rows = r.splitlines()
        if not rows or not re.match(r"[/A-Z\\]", rows[0]) or rows[0].startswith("I found"):
            return r
        names = [re.split(r"[/\\]", re.sub(r"/? \([^)]*\)$", "", x))[-1] for x in rows]
        return (f"I found {names[0]}" if len(rows) == 1 else f"I found {len(rows)}. The best match is {names[0]}") + ". It's on the screen. Say open it, and I will."
    if tool == "models" and args.get("do", "list") == "list" and " (" in r:
        rows = r.splitlines()
        on = [x.split(" (")[0] for x in rows if "; loaded" in x]
        return f"You have {len(rows)} model{'s' if len(rows) > 1 else ''}: " + ", ".join(x.split(" (")[0] for x in rows[:5]) + (f", and {len(rows) - 5} more" if len(rows) > 5 else "") + "." + \
            (f" Loaded now: {', '.join(on)}." if on else " None is loaded.") + " What each is good at is on the screen."
    if tool == "devices":
        names = re.findall(r"^- [^:]+(?::[^: ]+)*: (.+?) \(", r, re.M)
        return f"I can see {len(names)} devices: " + ", ".join(names[:6]) + (", and more on the screen." if len(names) > 6 else ".") if names else "Nothing is attached that I can see."
    if tool in ("generate_image", "generate_music"):
        return "Here it is. It's on the screen."
    return r[:700]


# ------------------------------------------------------------------------------------------------- done before
class Moves:
    """How spoken requests were carried out: the words → the one tool call that did it. The same words then need no
    model to decide. Kept only when nothing in them depends on the day, and forgotten when the user is not happy."""
    KEEP = 300

    def __init__(self, db):
        self.db = db
        self.last = None

    @staticmethod
    def key(text):
        return " ".join(w for w in digits(plain(text)).split() if w not in ("the", "a", "an", "my"))

    def get(self, text):
        row = (self.db.setting("voice_moves", {}) or {}).get(self.key(text))
        if not row or not self.db.setting("voice_remember_moves", True):
            return None
        self.last = self.key(text)
        return Do(row["tool"], dict(row["args"]), answer=row["answer"])

    def keep(self, text, tool, args, result):
        k = self.key(text)
        blob = f"{k} {json.dumps(args)}".lower()
        if len(k.split()) < 2 or len(k) > 160 or len(json.dumps(args)) > 800 or re.search(
                rf"\b(?:today|tomorrow|tonight|yesterday|now|this|that|it|them|these|those|again|other|last|next|same|here|{'|'.join(DAYS)}|\d{{4}}-\d\d)\b", blob):
            return False
        rows = dict(self.db.setting("voice_moves", {}) or {})
        rows.pop(k, None)
        rows[k] = {"tool": tool, "args": args, "answer": len(str(result)) > 260 or "\n" in str(result).strip() or str(result).lstrip()[:1] in "{["}
        while len(rows) > self.KEEP:
            rows.pop(next(iter(rows)))
        self.db.set_setting("voice_moves", rows)
        self.last = k
        return True

    def forget(self):
        rows = dict(self.db.setting("voice_moves", {}) or {})
        if self.last in rows:
            rows.pop(self.last)
            self.db.set_setting("voice_moves", rows)
        self.last = None


WRONG = re.compile(r"\b(?:that's|that is|that was|it's|it is|you're|you are|you got (?:it|that)|this is) (?:not (?:what|right|it|correct|true)|wrong|incorrect|useless|terrible|bad|stupid|annoying|not listening|not helping|not working)|"
                   r"\bwrong (?:one|answer|thing)\b|\bnot what i (?:asked|meant|said|wanted)\b|\bi (?:didn't|did not) (?:say|ask|mean|want)\b|\bdisappoint|\bfrustrat|\byou (?:don't|never|can't|didn't) (?:listen|understand|do|get|help|hear)\b", re.I)


# ------------------------------------------------------------------------------------------------- is it said to Kimi?
QUESTION = re.compile(r"^(?:what|what's|who|who's|where|where's|when|when's|why|how|how's|which|can|could|would|will|is there|are there|do i|does|did|should|shall|is|are|am i)\b", re.I)
ORDER = re.compile(r"^(?:open|close|start|stop|play|pause|show|tell|give|find|search|look|make|create|write|read|send|call|set|turn|change|switch|use|load|run|add|remove|delete|move|copy|save|remind|schedule|book|plan|"
                   r"explain|describe|summari[sz]e|translate|check|connect|disconnect|mute|unmute|increase|decrease|lower|raise|draw|generate|compose|build|install|update|download|compare|calculate|convert|list|count|"
                   r"help|wake|go|continue|repeat|say|speak|talk|sing|listen|google|try|teach|draft|edit|fix|put|take|bring|let's|cancel|quiz|analy[sz]e|research|answer|keep|remember|forget|record|transcribe|print|test)\b", re.I)
WISH = re.compile(r"\b(?:i want|i need|i'd like|i would like|i wanted|i was asking|i meant|i mean|i'm asking|i am asking|i asked|please|kimi|kimmy|you|your|you're|yourself|"
                  r"(?:tell|give|show|remind|send|wake|help|let|read|get|find|play|make) me)\b", re.I)
FIX = re.compile(r"^\W*(?:no\b|nope|not that|sorry|i mean|i meant|actually|instead|wait|also\b|and also|make (?:it|that)|rather|correction|don't\b|do not\b)", re.I)
TALKING_ABOUT = re.compile(r"\b(?:he|she|they|him|her|them|we|us|our|mum|mom|dad|babe|guys|bro|honey)\b", re.I)
NOISES = {"white noise": "a steady noise", "pink noise": "a steady noise", "static": "a steady noise", "noise": "a steady noise", "mechanical fan": "a fan", "hum": "a hum", "music": "music",
          "television": "a television", "radio": "a radio", "vacuum cleaner": "a vacuum cleaner", "typing": "typing", "computer keyboard": "typing", "cough": "a cough", "sneeze": "a sneeze",
          "laughter": "laughter", "baby cry, infant cry": "a baby crying", "crying, sobbing": "crying", "dog": "a dog", "bark": "a dog", "cat": "a cat", "door": "a door", "knock": "a knock",
          "smoke detector, smoke alarm": "a smoke alarm", "fire alarm": "a fire alarm", "siren": "a siren", "rain": "rain", "wind": "wind", "vehicle": "traffic", "car": "traffic", "water": "water",
          "dishes, pots, and pans": "dishes", "telephone": "a phone", "ringtone": "a phone", "alarm clock": "an alarm", "silence": "silence", "speech": "someone talking", "singing": "singing",
          "clapping": "clapping", "snoring": "snoring", "engine": "an engine", "air conditioning": "an air conditioner", "chewing, mastication": "eating"}


def noise_name(labels):
    """The first of the room model's labels that has a plain name: [["Cough", 0.6], …] → "a cough"."""
    return next((NOISES[n.lower()] for n, p in labels or [] if n.lower() in NOISES and p >= 0.2), "")


def attention(text, *, quieter=0.0, sounds=(), asked=False, first=False, busy=False, recent=99.0, strict=True):
    """"yes" (for Kimi), "no" (the room), "ask" (a person speaks, but to whom?), "repeat" (speech that made no sense).
    quieter: how many decibels under the user's own voice; sounds: what the room model heard in it, [[label, p]];
    asked: Kimi's last words were a question; first: nothing was said yet since Kimi woke up; busy: Kimi is thinking
    or working; recent: seconds since Kimi's last word."""
    w = words(text)
    if not w:
        return "no"
    named, rest = called(text)
    if named:
        return "yes"
    heard = {n.lower(): p for n, p in sounds or []}
    speech = max([heard.get(k, 0) for k in ("speech", "narration, monologue", "conversation", "female speech, woman speaking", "male speech, man speaking", "child speech, kid speaking", "whispering")], default=0)
    other = max([p for n, p in heard.items() if n in NOISES and n not in ("speech", "silence", "singing")], default=0)
    if heard and speech < 0.15 and other > 0.3:
        return "no"                                      # a cough, music, a door, written down as words
    if len(w) > 3 and len(set(w)) <= len(w) // 3:
        return "repeat" if first else "no"               # "I was just I was just I was just"
    agree = bool(AGREE.match(text))
    if asked:                                            # an answer is expected: nearly anything is one
        return "yes" if quieter < 16 else "ask"
    if WRONG.search(text):
        return "yes"                                     # the user is not happy: that is for Kimi, always
    if agree or (len(w) == 1 and not busy and not first and not ORDER.match(text) and "?" not in text):
        return "no"
    if quieter > 14:
        return "no"
    direct = bool(QUESTION.match(rest) or ORDER.match(plain(rest)) or "?" in text)
    wish = bool(WISH.search(text))
    about = bool(TALKING_ABOUT.search(text)) and not wish
    if busy:
        return "yes" if FIX.match(text) and (direct or wish or len(w) > 2) and not about else "no"
    if first:                                            # called a moment ago: it is for Kimi unless it is nothing
        return "yes" if len(w) > 1 or direct else "repeat"
    if (direct or wish or FIX.match(text)) and not about and quieter <= 9:
        return "yes"
    if not strict:
        return "yes" if len(w) > 2 else "no"
    if (direct or wish) or (len(w) >= 3 and recent < 8 and quieter <= 9):
        return "ask"
    return "no"


# ------------------------------------------------------------------------------------------------- tools for the model
SAME = [(r"\b(?:e-?mail|message|reply|inbox)\b", "mail message send gmail outlook slack"), (r"\b(?:meeting|calendar|appointment|agenda|diary)\b", "calendar event"),
        (r"\b(?:research|report|thorough|in depth|deep|write a (?:paper|report|document)|agent|harness|background|code|program)\b", "start_agent write_file"),
        (r"\b(?:hours|overnight|long[ -]running|until it is)\b", "start_long_task"), (r"\b(?:every|each|daily|weekly|recurring|morning)\b", "create_schedule"),
        (r"\b(?:when|whenever|as soon as|watch)\b", "create_trigger_task"), (r"\b(?:remember|note that|don't forget)\b", "remember save_memory memory"),
        (r"\b(?:earlier|last time|we talked|we discussed|previous chat)\b", "search_chats"), (r"\b(?:who|what|when|where|latest|news|price|current|today|score)\b", "web_search"),
        (r"\b(?:temperature|heater|fan|motor|robot|arm|move|bench|controller|sensor|board|device)\b", "devices device_inspect bench controller"),
        (r"\b(?:wallpaper|dark mode|light mode|theme|night light|font|mouse speed|touchpad|system setting)\b", "setting_set setting_get"),
        (r"\b(?:install|uninstall)\b", "install_program app_install app_remove"), (r"\b(?:write|draft|letter|document|note|essay|save)\b", "write_file"),
        (r"\b(?:read|summari[sz]e|what does|file|folder|document|pdf)\b", "find_files read_file list_files"), (r"\b(?:command|terminal|shell|script|calculate|compute|percent|how many|how much|average)\b", "run_python run_command"),
        (r"\b(?:song|songs|remix|singing|vocals|karaoke|tune|melody|tempo|music)\b", "remix_song split_song what_song about_song generate_music"), (r"\bvoices?\b", "who_is_talking remember_voice"),
        (r"\bmodels?\b", "models best_model use_model"), (r"\b(?:screenshot|on my screen|look at)\b", "screenshot look_at_image"), (r"\bskill\b", "load_skill"), (r"\b(?:game|build an app|make an app)\b", "build_app play_game"),
        (r"\b(?:settings?|(?:keep|stop) listening|listen(?:ing)? longer|your voice|speak|talk (?:faster|slower)|default model|game mode|notifications?)\b", "change_setting"), (r"\b(?:task|tasks|running|working on)\b", "running_work stop_work run_schedule")]
STAPLES = ("web_search", "find_files", "start_agent", "devices")


def first_line(text, most=120):
    text = re.sub(r"^\[[^\]]*\]\s*", "", " ".join(str(text or "").split()))
    s = re.split(r"(?<=[.!?])\s", text)[0]
    return s if len(s) <= most else s[:most].rsplit(" ", 1)[0] + "…"


def signature(t):
    """One tool in one line: weather(places*, days) — The weather now …"""
    props, need = (t.parameters or {}).get("properties") or {}, (t.parameters or {}).get("required") or []
    args = []
    for k, v in list(props.items())[:8]:
        v = v if isinstance(v, dict) else {}
        opts = v.get("enum")
        kind = "|".join(str(x) for x in opts[:12]) if opts else {"array": "list", "integer": "number", "number": "number", "boolean": "true/false", "object": "object"}.get(v.get("type") if isinstance(v.get("type"), str) else "", "")
        args.append(f"{k}{'*' if k in need else ''}{': ' + kind if kind else ''}")
    return f"- {t.name}({', '.join(args)}): {first_line(t.description)}"


def shortlist(tools, text, most=6):
    from .runner import _stem
    t = str(text or "").lower()
    skip = {"the", "and", "for", "you", "can", "with", "that", "this", "have", "want", "what", "from", "please", "could", "would", "need", "are", "how", "some", "kimi"}
    want = {_stem(w) for w in re.findall(r"[a-z0-9]+", t) if len(w) > 2 and w not in skip}
    named = {}
    for pattern, names in SAME:
        if re.search(pattern, t):
            for n in names.split():
                named[n] = named.get(n, 0) + 4
    rows = []
    for i, tool in enumerate(tools):
        name = tool.name.lower().rsplit("__", 1)[-1]
        have, about = {_stem(w) for w in re.split(r"[_\W]+", name)}, {_stem(w) for w in re.findall(r"[a-z0-9]+", (tool.description or "").lower()[:400])}
        score = 3 * len(want & have) + 0.8 * len(want & about) + max([v for n, v in named.items() if n == name or (n in have and "_" not in n)], default=0)
        rows.append((score, -i, tool))
    rows.sort(key=lambda r: (-r[0], -r[1]))
    out = [r[2] for r in rows if r[0] >= 2][:most]
    for n in STAPLES:
        if len(out) >= max(3, most - 1):
            break
        out += [t_ for t_ in tools if t_.name == n and t_ not in out]
    return out
