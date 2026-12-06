# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Experimental "Missed events": re-offer a missed, time-limited social-media side activity by marking its
announcement post read in SocialMediaPostSaveData (Save Garage feature module, shown in the Completion tab). Story mode
only. GitHub issue #29, reported by eversi1ver, who read the method on a GTA forum post.

THE ONE EVENT (so far): the Chapter 3 "1010 x Grotti Collab". It starts from the Snapmatic post "NEW 1010xGROTTI
COLLAB" by @iamawake1010 (account ed8520c2): photograph five murals around Vice City, enter code 1010 at the keypad
garage behind Slator Towing, and win a one-off '95 Grotti Cheetah and its garage. It is a Chapter-3 activity that
normally can no longer be started once Chapter 4 begins.

WHERE IT LIVES (ScriptSaveBlock 24d043f2 / ScriptSocialMedia 557e6aef / 45a134ec)
  SocialMediaPostSaveData (480afae2) is a fixed table of 2,176 slots, each {PostId 08a36043, PostStateFlags 56350faf}.
  The collab post 0x5f5eeb7e sits in slot 89 (the forum method's "entry No. 89") from the first Chapter 3 save on, with
  flags 0, and stays there unchanged in every later save we have, Chapter 4 and the ending included (22 game-written
  saves checked; research dev_scratch/issue29_1010_research.md). Earlier saves hold an empty slot (PostId 0x00000000):
  the post is not registered yet, so there is nothing to re-offer.

WHAT IT WRITES (that one slot's PostStateFlags, nothing else)
  PostStateFlags is two 16-bit halves: Lucia in the low half, Jason in the high half (bit n and bit n+16 are the same
  thing for the other character). Bit 0/16 is "seen/read", bit 1/17 is "delivered to that character's feed".
    * mode 'read'      -> 1       (0x1): Lucia's "seen" bit, exactly the forum method (slot 89 flags 0 -> 1). Default.
    * mode 'delivered' -> 131075  (0x20003): delivered to both characters and read by Lucia, the state the game itself
                                   writes once a delivered post has been opened (seen 107 times across game-written
                                   saves, against 370 for value 1 and 1,069 for the delivered-only 0x20002).
  The mode's bits are added to what the slot holds (OR), so a bit the game wrote is never cleared: from 0, the value
  every unopened collab post in our saves has, that is exactly 1 or 131075; a post the game delivered but nobody
  opened (0x20002) becomes 0x20003. Only the chosen slot's PostStateFlags integer is replaced in place; the post ID,
  every other slot and every byte of the section outside that integer are left exactly as the game wrote them.
  Applying the same choice twice changes nothing (a slot that already has the mode's bits is left alone).

WHEN IT IS OFFERED (read()'s 'state' and 'canReoffer')
  * 'not_reached': the post isn't registered yet (before Chapter 3): nothing to re-offer.
  * 'missed': registered, never opened by either character (no bit 0/16), and the save has flowchapter3complete:
    the window is over. This is the PS5-tested case (#68). Re-offerable.
  * 'unopened': registered and never opened, but still in Chapter 3 (or the chapter can't be read): the post has not
    reached the feed yet. Re-offerable too: it is the forum method's original case (eversi1ver, Chapter 3).
  * 'opened': a character has seen the post (the game's own value, or ours): it is not offered again.
  * 'done': the closing post 7ee3eb93 "The 1010xGROTTI competition is now closed and a winner has been chosen!" is
    registered (slot 95). Seen in a Chapter 3 save from another player who played the collab: slot 89 flags 21, the
    five clue posts in slots 90-94 (162fd921, e44a767b, 60116e03, 3cfda7dc, 87cfbd83) and the closing post in 95.

THE OTHER MISSABLES (1.49.0, detect only; No Paws Clause re-offer since 1.50.0, experimental)
  read() also lists the other missable events whose state a save can show, so a player sees what this save missed.
  Bad Driver! can't be brought back: we don't know which record would re-arm it, so apply() refuses it
  ('not_reofferable'). Each is graded from game-written saves (owner's playthroughs A and B, and saves from five other
  players; research in the missables-149 and events-research notes):
    * No Paws Clause (the "furry" event; the game's own name, text 4e808b50 = joaat('ie_polcc')). A night-time random
      encounter from Chapter 3 on: police corner Chase, a man in a fox costume, on Miramar Drive in Crosstown; give
      him a ride, lose the cops and take him to the Furverts' hideout on Starfish Island. Reward: the Furry DW-9 or
      $12,500, and the hideout. It is lost when the police kill Chase. 'missed' is either of (the first that matches
      is the evidence):
        - ScriptContentPersistent (c5c89169 / 45a134ec) GlobalPersistentBoolData 7e28a2a9 holds 170620f5 = true,
          2831d744 = false, 2cd19999 = true and aa20df6a = true (all four, these values: every killed save, 4 of 4
          players, and no other save);
        - the news article ed837404 "Vice City police release furry from its miserable life" (ScriptNewsApp
          94038a79, NewsArticleSaveData fd98f03c, ArticleId 4e58752b).
      'done' (Chase survived) when neither matches and the save holds GlobalPersistentIntData 0924889d 222ce3c0
      (written when the encounter happens, whatever the outcome) or the post 43eb0f17 "AWOOO AWOOO! Isn't it funny cops
      hate furries..." (the furry account's slot 1707; slots 1703-1706 hold its four earlier posts from the game's
      start). Up to the first 1.50.0 build that post was a 'missed' sign, but the first rescued save (an Xbox save,
      the Furry DW-9 received; events-research notes 2c) has it too: it marks "met Chase", not "killed". Then 'open'
      from Chapter 3, 'not_reached' before. The Furry DW-9 (item and unlock 879291fc) decides nothing: the rescued
      save has it at unlock 15, but so does a never-met save another editor touched, and two killed saves own it.
      The article 91a0570c "Young people fear the future not the
      furries" is NOT a sign of anything: it was read as a success marker up to 1.49.0, but it is generic late-game
      news (a save where Chase was killed has it too), so 1.49.0 called that killed save "probably done". Missed is
      now checked first and 91a0570c is not read at all.
      RE-OFFER (experimental, not tested on a PS5): only on a 'missed' save (the bools or the article: never on a
      rescued or met save), remove {222ce3c0} from 0924889d and the
      four bools from 7e28a2a9, nothing else (the article, the post, 3eeac45c and the inventory stay). A deleted key
      reads as its default, which is what every save that never met Chase has. Whether this re-arms the encounter
      (about 40 % by the research: the script may also check something we can't see) and whether the reward is given
      again are unknown. See NP_BOOLS, NP_MET, _nopaws_plan() and _apply_nopaws().
    * Bad Driver! (completion record 0aabbf63). A Chapter 4 task: find Felipe at the bar in Millport before Power
      Play. Done = the record is in ScriptGameCompletion; missed = no record once flowchapter4complete is set (a 100%
      save from another player has every other side task and not this one). Re-offering it would mean re-opening a
      chapter-bound mission flow: not offered.
  The chapter comes from ContentTags 8496351d (ActiveContentTags 87fcfc4b, TagId 964561c1): flowchapterN while in
  chapter N, flowchapterNcomplete after it (named in the issue #29 research). A save without the tags reads as
  'chapter unknown', and every state that needs it is 'unknown' then.
  Not covered, because nothing in our saves records them (no id, post or article found): Race Against Yago (Chapter
  3 hourglass race), "This Is a Free Call From..." (Chapter 4 hourglass pickup), Shirley's rum and scooter
  (Chapter 1), Vicki's private dance (Chapter 2) and the balcony meditation (Chapter 1, a "done" stat per spot only).

RISK: tested in game. A user confirmed the edit re-opens the activity on a save already past the story (Chapter 4 or
later), where it normally can no longer be started; the forum method was reported on a Chapter 3 save (eversi1ver's
play-through). sk666 then played the re-offered task to the end on a PS5 and got the car and the garage (issue #68). Card gta-main-11, issues #29 and #68. Credit: eversi1ver and the GTA forum post whose author described
the "entry 89, 0 -> 1" method, and Kumima who wrote the steps up in issue #68.
No Paws Clause's re-offer (1.50.0) is experimental and NOT tested on a PS5: the detection is confirmed on every killed
save we have (4 of 4 players), the re-arm is a guess. PS5 test plan: dev_scratch/nopaws_150_ps5_test_plan.md (a copy
of a killed End of the Road save with the five keys removed, then Miramar Drive at night).
WITHDRAWN in 1.52.0: tested on a PS5 by dewrano (Discord, 6 Dec 2026): with the five keys removed, the encounter
didn't come back over about ten in-game nights. So removing them isn't enough to re-arm it, and the re-offer is no
longer offered (NOPAWS_REOFFER False: canReoffer False, reason 'not_working'; _apply_nopaws refuses with
event_not_missed). Detection stays.
"""
import featurelib as fl

FEATURE = 'missedEvents'
SEC = 0x557e6aef                                  # ScriptSocialMedia
SCRIPT = '$0x24d043f2'                            # ScriptSaveBlock wrapper
INNER = '$0x45a134ec'
K_POSTS = '$0x480afae2'                           # SocialMediaPostSaveData: the fixed post table
K_POSTID = '$0x08a36043'                          # PostId, written as {"$data":"0x........"}
K_PFLAGS = '$0x56350faf'                          # PostStateFlags, a plain integer

# mode -> the PostStateFlags value it writes (see the module docstring). 'read' is the forum method; 'delivered' is a
# game-written "delivered to both and read" value offered as a fallback.
MODES = {'read': 1, 'delivered': 131075}
DEFAULT_MODE = 'read'

# The missed events this can re-offer. Each: its announcement post, the fixed slot it sits in (the forum method's
# "entry N"), the social account that posts it, and text for the UI. Only the 1010 collab for now.
EVENTS = [
    {'key': 'collab1010', 'post': 0x5f5eeb7e, 'slot': 89, 'account': 0xed8520c2,
     'name': '1010 x Grotti Collab', 'chapter': 3, 'status': 'tested', 'donePost': 0x7ee3eb93},
]
BY_KEY = {e['key']: e for e in EVENTS}
SEEN = 0x10001                                    # bit 0 (Lucia) / 16 (Jason): the post has been opened

# The other missables (see THE OTHER MISSABLES). 'missed' / 'done': the evidence that marks it in a save, in the order
# it is checked (missed first), as (kind, id): 'article' = a ScriptNewsApp ArticleId, 'post' = a social PostId anywhere
# in the table, 'record' = a ScriptGameCompletion content id, 'bools' = a {key: value} set of
# ScriptContentPersistent bools that must all be there with these values, 'int' = a ScriptContentPersistent int key
# that is there (any value). 'closed' = the chapter after which no record means missed.
# 'doneGrade' says how sure the 'done' reading is. 'reoffer': the event can be re-offered (_nopaws_plan).
NP_BOOLS = {0x170620f5: True, 0x2831d744: False, 0x2cd19999: True, 0xaa20df6a: True}   # written when Chase is killed
NOPAWS_REOFFER = False                           # withdrawn in 1.52.0: removing the keys didn't re-arm it on a PS5
NP_MET = 0x222ce3c0                               # Int: the encounter happened (either outcome)
MISSABLES = [
    {'key': 'noPawsClause', 'name': 'No Paws Clause', 'chapter': 3, 'kind': 'encounter', 'label': 0x4e808b50,
     'missed': [('bools', NP_BOOLS), ('article', 0xed837404)],
     'done': [('int', NP_MET), ('post', 0x43eb0f17)], 'doneGrade': 'confirmed',          # met Chase, not killed
     'reoffer': 'experimental'},
    {'key': 'badDriver', 'name': 'Bad Driver!', 'chapter': 4, 'kind': 'task',
     'done': [('record', 0x0aabbf63)], 'closed': 4, 'doneGrade': 'confirmed'},
]
MISSABLE_KEYS = {m['key'] for m in MISSABLES}
REOFFER_MISSABLES = {m['key'] for m in MISSABLES if m.get('reoffer')}

# ---------------------------------------------------------------- other stores read for the states (read only)
SEC_TAGS = 0x8496351d                             # ContentTags (code block)
CODE = '$0x7a47cb05'
K_ACTIVE_TAGS, K_TAG_ID = '$0x87fcfc4b', '$0x964561c1'
SEC_NEWS = 0x94038a79                             # ScriptNewsApp (script block)
K_ARTICLES, K_ARTICLE_ID = '$0xfd98f03c', '$0x4e58752b'
SEC_COMPLETION = 0x5299e475                       # ScriptGameCompletion (script block)
K_RECORDS, K_RECORD_ID = '$0x7ed0c5af', '$0xea0ddfb4'
# flowchapterN / flowchapterNcomplete, by joaat (issue #29 research: present exactly during / after each chapter)
CHAPTER_TAGS = {0x01612dbb: 1, 0x63f7f2eb: 2, 0x35c1167e: 3, 0x47b03a5c: 4, 0x98175b29: 5}
CHAPTER_DONE_TAGS = {0xb09393b7: 1, 0xb3156907: 2, 0xcc9b51b9: 3, 0x009dfbed: 4}
SEC_SCP = 0xc5c89169                              # ScriptContentPersistent (script block)
K_GP_INTS, K_GP_BOOLS = '$0x0924889d', '$0x7e28a2a9'   # GlobalPersistentIntData / GlobalPersistentBoolData
K_GP_ID, K_GP_VAL = '$0x6098a50e', '$0xf4e53011'       # each entry: {key: {"$data": "0x........"}, value}


# ---------------------------------------------------------------- reading the post table
def _posts(t):
    """(posts-array start, [(slot start, slot end)]) of SocialMediaPostSaveData."""
    inner_s, _ = fl.walk(t, SCRIPT, fl.key(SEC), INNER)
    posts_s, _ = fl.member(t, inner_s, K_POSTS)
    return posts_s, fl.elements(t, posts_s)


def _fields(t, span):
    """{key: (value start, value end)} of one post slot object."""
    return {k: (vs, ve) for k, vs, ve in fl.members(t, span[0])}


def _post_id(t, span):
    """The PostId of a slot (an int), from {"$data":"0x........"}."""
    vs, ve = _fields(t, span)[K_POSTID]
    ds, de = {k: (a, z) for k, a, z in fl.members(t, vs)}['$data']
    return int(t[ds + 1:de - 1], 16) & fl.M32          # strip the quotes around the hex string


def _flags_span(t, span):
    return _fields(t, span)[K_PFLAGS]


def _find(t, els, post):
    """Index of the slot holding this post id, or None. The fixed slot is checked first (the forum method's entry
    number), then the whole table as a fallback, so it still works if a future save ever reorders the slots."""
    needle = b'"$data":"0x%08x"' % post
    for i, span in enumerate(els):
        if t.find(needle, span[0], span[1]) != -1:
            return i
    return None


def _state(t, els, ev):
    """(index, (flags start, flags end), current flags int) for an event's post, or (None, None, None) when the
    post is not in this save yet."""
    idx = ev['slot']
    if not (0 <= idx < len(els)) or _post_id(t, els[idx]) != ev['post']:
        idx = _find(t, els, ev['post'])
        if idx is None:
            return None, None, None
    fs, fe = _flags_span(t, els[idx])
    return idx, (fs, fe), int(t[fs:fe])


def _id(v):
    """An id written as {"$data":"0x........"} (or a plain int) -> unsigned int, else None."""
    if isinstance(v, dict):
        v = v.get('$data')
        try:
            return int(v, 16) & fl.M32
        except (TypeError, ValueError):
            return None
    return v & fl.M32 if isinstance(v, int) and not isinstance(v, bool) else None


def _section_doc(save, sec, wrapper):
    """Parsed payload of a section, or None when the save has no such section or another layout."""
    import json
    try:
        d = json.loads(save.text(sec))
        if wrapper == 'code':
            return d[CODE][fl.key(sec)]
        return d[SCRIPT][fl.key(sec)][INNER]
    except (fl.money.SaveError, ValueError, KeyError, TypeError, IndexError, AttributeError):
        return None       # no such section (money.SaveError covers FeatureError too) or another layout


def chapter(save):
    """(chapter in progress or None, highest chapter completed) from the save's content tags, or None when the save
    has no readable ContentTags (then every chapter-bound state is 'unknown')."""
    d = _section_doc(save, SEC_TAGS, 'code')
    if not isinstance(d, dict) or not isinstance(d.get(K_ACTIVE_TAGS), list):
        return None
    tags = {_id(e.get(K_TAG_ID)) for e in d[K_ACTIVE_TAGS] if isinstance(e, dict)}
    cur = [n for h, n in CHAPTER_TAGS.items() if h in tags]
    done = [n for h, n in CHAPTER_DONE_TAGS.items() if h in tags]
    if not cur and not done:
        return None
    return (max(cur) if cur else None, max(done) if done else 0)


def _articles(save):
    d = _section_doc(save, SEC_NEWS, 'script')
    if not isinstance(d, dict) or not isinstance(d.get(K_ARTICLES), list):
        return None
    return {_id(e.get(K_ARTICLE_ID)) for e in d[K_ARTICLES] if isinstance(e, dict)}


def _records(save):
    d = _section_doc(save, SEC_COMPLETION, 'script')
    if not isinstance(d, dict) or not isinstance(d.get(K_RECORDS), list):
        return None
    return {_id(e.get(K_RECORD_ID)) for e in d[K_RECORDS] if isinstance(e, dict)}


def _reached(ch, n):
    """True / False / None (unknown): has the save reached chapter n?"""
    if ch is None:
        return None
    cur, done = ch
    return done >= n or (cur or 0) >= n


def _post_state(ch, present, flags, done=False):
    """The collab post's state (see WHEN IT IS OFFERED)."""
    if not present:
        return 'not_reached'
    if done:
        return 'done'
    if flags & SEEN:
        return 'opened'
    return 'missed' if ch is not None and ch[1] >= 3 else 'unopened'


def _globals(save):
    """({key: [values]} of GlobalPersistentBoolData, the same of GlobalPersistentIntData) from ScriptContentPersistent,
    or None when the save has no such section or another layout. Values are lists so a key written twice shows."""
    d = _section_doc(save, SEC_SCP, 'script')
    if not isinstance(d, dict):
        return None
    out = []
    for k in (K_GP_BOOLS, K_GP_INTS):
        lst = d.get(k)
        if not isinstance(lst, list):
            return None
        got = {}
        for e in lst:
            h = _id(e.get(K_GP_ID)) if isinstance(e, dict) else None
            if h is None or K_GP_VAL not in e:
                return None
            got.setdefault(h, []).append(e[K_GP_VAL])
        out.append(got)
    return tuple(out)


def _bools_match(bools, want):
    """True when every key of want is in the bool list once, with exactly that value."""
    return all(bools.get(k) == [v] for k, v in want.items())


def _missable_state(m, ch, articles, post_ids, records, gp=None):
    """(state, evidence) of a missable: 'missed', 'done' ('done_likely' for a done sign graded likely), 'open' (in or
    past its window, no sign either way), 'not_reached' or 'unknown'. evidence: the (kind, hex id) that decided it, or
    None. Missed is checked first: a sign of the miss outranks anything else the save holds (1.49.0 checked 'done'
    first and read a killed No Paws Clause save as probably done)."""
    bools, ints = gp if gp else (None, None)
    stores = {'article': articles, 'post': post_ids, 'record': records, 'int': ints}
    for kind, x in m.get('missed', ()):
        if kind == 'bools':
            if bools is not None and _bools_match(bools, x):
                return 'missed', ('bools', '/'.join(fl.hexid(k) for k in x))
        elif stores[kind] is not None and x in stores[kind]:
            return 'missed', (kind, fl.hexid(x))
    for kind, x in m.get('done', ()):
        if stores[kind] is not None and x in stores[kind]:
            return ('done' if m['doneGrade'] == 'confirmed' else 'done_likely'), (kind, fl.hexid(x))
    reached = _reached(ch, m['chapter'])
    if 'closed' in m and ch is not None and ch[1] >= m['closed']:
        need = [k for k, _ in m['done']]
        if all(stores[k] is not None for k in need):
            return 'missed', ('chapter', '%d' % m['closed'])
        return 'unknown', None
    if reached is None:
        return 'unknown', None
    if not reached:
        return 'not_reached', None
    return ('unknown' if 'closed' in m else 'open'), None


# ---------------------------------------------------------------- No Paws Clause re-offer (experimental)
def _nopaws_plan(gp):
    """What the No Paws Clause re-offer removes from this save, given _globals(): ([bool keys], [int keys]), only the
    keys that are there. Raises FeatureError event_layout when the five keys aren't as the game writes them (a key
    twice, an int that isn't an int, the four bools only partly there or with other values: a state no save of ours
    has, so it is refused rather than guessed at)."""
    if gp is None:
        raise fl.FeatureError('event_layout')
    bools, ints = gp
    have = [k for k in NP_BOOLS if k in bools]
    if have and not _bools_match(bools, NP_BOOLS):
        raise fl.FeatureError('event_layout')                # some of the four, or other values: not the killed record
    met = ints.get(NP_MET)
    if met is not None and (len(met) != 1 or not isinstance(met[0], int) or isinstance(met[0], bool)):
        raise fl.FeatureError('event_layout')
    return have, ([NP_MET] if met is not None else [])


def _nopaws_info(gp, state):
    """read()'s re-offer fields for No Paws Clause: canReoffer (missed, and something left to remove), alreadyOn
    (missed, and the five keys are gone already: re-offered, or a save that never had them), and the keys there."""
    if state != 'missed':
        return {'canReoffer': False, 'alreadyOn': False, 'reason': 'not_missed', 'remove': []}
    try:
        bools, ints = _nopaws_plan(gp)
    except fl.FeatureError:
        return {'canReoffer': False, 'alreadyOn': False, 'reason': 'layout', 'remove': []}
    keys = [fl.hexid(k) for k in ints + bools]
    if not NOPAWS_REOFFER:
        return {'canReoffer': False, 'alreadyOn': not keys, 'reason': 'not_working', 'remove': keys}
    return {'canReoffer': bool(keys), 'alreadyOn': not keys, 'reason': None if keys else 'nothing_to_remove',
            'remove': keys}


def read(b):
    """The missed events of this save (GET /api/completion's 'missedEvents'). Post events (EVENTS): whether the post is
    in the save ('present'), its slot, its PostStateFlags, whether it already has one of our values ('alreadyOn'), its
    'state' and whether it can be re-offered ('canReoffer'). The other missables (MISSABLES): their 'state' and the
    evidence; No Paws Clause also says whether it can be re-offered ('canReoffer', status 'experimental'), whether it
    is re-offered already ('alreadyOn') and which keys the re-offer would remove ('remove'). 'chapter' is [chapter in
    progress, highest completed] or None."""
    s = fl.Save(b)
    t = s.text(SEC)
    try:
        _, els = _posts(t)
    except (fl.FeatureError, ValueError, KeyError, IndexError):
        return {'feature': FEATURE, 'events': [], 'problem': 'layout_changed', 'risk': 'tested'}
    ch = chapter(s)
    try:
        post_ids = {_post_id(t, span) for span in els}
    except (fl.FeatureError, ValueError, KeyError, IndexError):
        post_ids = None
    events = []
    for ev in EVENTS:
        idx, _, flags = _state(t, els, ev)
        present = idx is not None
        state = _post_state(ch, present, flags or 0, done=bool(post_ids and ev.get('donePost') in post_ids))
        events.append({'key': ev['key'], 'name': ev['name'], 'kind': 'post', 'post': fl.hexid(ev['post']),
                       'account': fl.hexid(ev['account']), 'slot': idx if present else ev['slot'], 'present': present,
                       'flags': flags if present else None, 'alreadyOn': bool(present and flags in MODES.values()),
                       'state': state, 'canReoffer': state in ('missed', 'unopened'), 'status': ev['status'],
                       'chapterWindow': ev['chapter']})
    articles, records, gp = _articles(s), _records(s), _globals(s)
    for m in MISSABLES:
        state, evidence = _missable_state(m, ch, articles, post_ids, records, gp)
        ev = {'key': m['key'], 'name': m['name'], 'kind': m['kind'], 'state': state,
              'evidence': list(evidence) if evidence else None, 'canReoffer': False, 'status': None,
              'reason': 'edit_unknown', 'chapterWindow': m['chapter']}
        if m.get('label') is not None:
            ev['label'] = fl.hexid(m['label'])                # the game's text key for its name
        if m.get('reoffer'):
            ev.update(_nopaws_info(gp, state), status=m['reoffer'])
        events.append(ev)
    return {'feature': FEATURE, 'events': events, 'values': dict(MODES), 'default': DEFAULT_MODE, 'risk': 'tested',
            'chapter': list(ch) if ch else None}


# ---------------------------------------------------------------- writing
def _pairs(t):
    """[(post id, flags)] of every slot: used to prove an edit changed only the slots it meant to."""
    _, els = _posts(t)
    return [(_post_id(t, s), int(t[slice(*_flags_span(t, s))])) for s in els]


def apply(b, choice):
    """choice: {event key: True | 'read' | 'delivered'} for each missed post event to re-offer; True means the default
    mode ('read'); for 'noPawsClause': True (or 'remove'). -> (new bytes, log). A post event adds the mode's bits to
    exactly its post's PostStateFlags, nothing else; a slot that already has them is left as it is, so applying the same
    choice twice changes nothing. No Paws Clause: see _apply_nopaws. A detect-only missable is refused with
    'not_reofferable', an unknown key with 'unknown_event'."""
    choice = choice or {}
    if not isinstance(choice, dict):
        raise fl.FeatureError('bad_request')
    wanted, nopaws = {}, False
    for key, val in choice.items():
        if not val:
            continue
        if key in REOFFER_MISSABLES:
            if val is not True and val != 'remove':
                raise fl.FeatureError('bad_request')
            nopaws = True
            continue
        if key in MISSABLE_KEYS:
            raise fl.FeatureError('not_reofferable')      # detected only: no known edit brings it back
        if key not in BY_KEY:
            raise fl.FeatureError('unknown_event')
        mode = DEFAULT_MODE if val is True else val
        if mode not in MODES:
            raise fl.FeatureError('bad_request')
        wanted[key] = mode
    log = []
    if wanted:
        b, log = _apply_posts(b, wanted)
    if nopaws:
        b, more = _apply_nopaws(b)
        log += more
    return b, log


def _apply_posts(b, wanted):
    """{event key: mode} -> (new bytes, log): the post events' bits (see apply)."""
    s = fl.Save(b)
    t = s.text(SEC)
    posts_s, els = _posts(t)
    plans = []                                               # (event, index, (flags start, flags end), old, new)
    for key, mode in wanted.items():
        ev = BY_KEY[key]
        idx, span, old = _state(t, els, ev)
        if idx is None:
            raise fl.FeatureError('post_missing')            # the save predates the post: nothing to re-offer
        new = old | MODES[mode]                              # add the mode's bits, never clear the game's
        if old != new:
            plans.append((ev, idx, span, old, new))
    if not plans:
        return b, []
    before = t
    posts_end = fl.value_end(before, posts_s)
    # replace the chosen flags in place, from the end of the text back so the earlier spans stay valid
    for ev, idx, (fs, fe), old, new in sorted(plans, key=lambda p: -p[2][0]):
        if int(t[fs:fe]) != old:
            raise fl.FeatureError('verify_failed')
        t = fl.splice(t, fs, fe, b'%d' % new)
    # read back: the same table size, only the planned slots changed and by exactly the planned value, and every byte
    # of the section outside the post table left alone
    new_posts_s, new_els = _posts(t)
    if new_posts_s != posts_s or len(new_els) != len(els):
        raise fl.FeatureError('verify_failed')
    if before[:posts_s] != t[:posts_s] or before[posts_end:] != t[fl.value_end(t, posts_s):]:
        raise fl.FeatureError('verify_failed')
    want = {idx: new for _, idx, _, _, new in plans}
    before_pairs, after_pairs = _pairs(before), _pairs(t)
    for i, (bp, ap) in enumerate(zip(before_pairs, after_pairs)):
        if ap != ((bp[0], want[i]) if i in want else bp):
            raise fl.FeatureError('verify_failed')
    s.set_text(SEC, t)
    log = [{'what': 'missed_event', 'event': ev['key'], 'label': 'Re-offer: ' + ev['name'], 'name': ev['name'],
            'mode': mode, 'slot': idx, 'post': fl.hexid(ev['post']), 'from': old, 'to': new}
           for (ev, idx, _, old, new), mode in zip(plans, (wanted[p[0]['key']] for p in plans))]
    return s.build(), log


def _nopaws_state(s):
    """(state, evidence, _globals()) of No Paws Clause in a parsed save, read exactly as read() reads it."""
    m = next(x for x in MISSABLES if x['key'] == 'noPawsClause')
    try:
        t = s.text(SEC)
        post_ids = {_post_id(t, span) for span in _posts(t)[1]}
    except (fl.FeatureError, fl.money.SaveError, ValueError, KeyError, IndexError):
        post_ids = None
    gp = _globals(s)
    state, evidence = _missable_state(m, chapter(s), _articles(s), post_ids, _records(s), gp)
    return state, evidence, gp


def _gp_lists(t):
    """{list key: ((start, end), [(element start, end)], [key id])} of the two global persistent lists, from the
    section text. Raises FeatureError event_layout when a list isn't the compact array the game writes."""
    try:
        inner_s, _ = fl.walk(t, SCRIPT, fl.key(SEC_SCP), INNER)
        out = {}
        for k in (K_GP_INTS, K_GP_BOOLS):
            ls, le = fl.member(t, inner_s, k)
            els = fl.elements(t, ls)
            if t[ls:le] != b'[' + b','.join(t[x:y] for x, y in els) + b']':
                raise fl.FeatureError('event_layout')
            ids = []
            for x, _ in els:
                vs, ve = fl.member(t, x, K_GP_ID)
                ds, de = fl.member(t, vs, '$data')
                ids.append(int(t[ds + 1:de - 1], 16) & fl.M32)
            out[k] = ((ls, le), els, ids)
        return out
    except (fl.FeatureError, ValueError, IndexError):
        raise fl.FeatureError('event_layout')


def _apply_nopaws(b):
    """Re-offer No Paws Clause (experimental, see THE OTHER MISSABLES): on a save that reads 'missed', remove the
    entry 222ce3c0 from GlobalPersistentIntData and the four killed-Chase bools from GlobalPersistentBoolData in
    ScriptContentPersistent, the keys that are there and nothing else. -> (new bytes, log). Refused with
    event_not_missed on any other state, event_layout when the keys or lists aren't as the game writes them (or a
    list would be left empty). Nothing to remove (re-offered already) changes nothing. Read back: every other section
    byte-identical, the section's bytes outside the two lists identical, every other entry of the two lists
    byte-identical and in order, the parsed section equal to the old one minus exactly those entries, and the five
    keys gone."""
    s = fl.Save(b)
    state, _, gp = _nopaws_state(s)
    if state != 'missed' or not NOPAWS_REOFFER:
        raise fl.FeatureError('event_not_missed')
    rm_bools, rm_ints = _nopaws_plan(gp)
    if not rm_bools and not rm_ints:
        return b, []
    import json
    before = s.text(SEC_SCP)
    lists = _gp_lists(before)
    remove = {K_GP_INTS: set(rm_ints), K_GP_BOOLS: set(rm_bools)}
    t = before
    kept = {}
    for k in sorted(lists, key=lambda k: -lists[k][0][0]):    # the later list first, so the earlier span holds
        (ls, le), els, ids = lists[k]
        hit = [i for i, h in enumerate(ids) if h in remove[k]]
        if len(hit) != len(remove[k]):
            raise fl.FeatureError('event_layout')             # a key twice, or the parsed and the raw lists disagree
        keep = [before[x:y] for i, (x, y) in enumerate(els) if i not in hit]
        if not keep:
            raise fl.FeatureError('event_layout')             # never leave a list empty: how the game writes that is unknown
        kept[k] = keep
        t = fl.splice(t, ls, le, b'[' + b','.join(keep) + b']')
    # read back
    try:
        after = _gp_lists(t)
    except fl.FeatureError:
        raise fl.FeatureError('verify_failed')
    spans_b = sorted(v[0] for v in lists.values())
    spans_a = sorted(v[0] for v in after.values())
    cut = lambda txt, sp: [txt[:sp[0][0]], txt[sp[0][1]:sp[1][0]], txt[sp[1][1]:]]
    if cut(before, spans_b) != cut(t, spans_a):
        raise fl.FeatureError('verify_failed')                # a byte outside the two lists changed
    for k, (_, els, ids) in after.items():
        if [t[x:y] for x, y in els] != kept[k] or set(ids) & remove[k]:
            raise fl.FeatureError('verify_failed')
    exp = json.loads(before)
    inner = exp[SCRIPT][fl.key(SEC_SCP)][INNER]
    for k in (K_GP_INTS, K_GP_BOOLS):
        inner[k] = [e for e in inner[k] if _id(e[K_GP_ID]) not in remove[k]]
    if json.loads(t) != exp:
        raise fl.FeatureError('verify_failed')
    s.set_text(SEC_SCP, t)
    out = s.build()
    s2 = fl.Save(out)
    if {e[0]: x for e, x in zip(s2.ents, s2.secs) if e[0] != SEC_SCP} != \
            {e[0]: x for e, x in zip(s.ents, s.secs) if e[0] != SEC_SCP} or s2.text(SEC_SCP) != t:
        raise fl.FeatureError('verify_failed')
    if _nopaws_plan(_globals(s2)) != ([], []):
        raise fl.FeatureError('verify_failed')
    keys = [fl.hexid(k) for k in rm_ints + rm_bools]
    return out, [{'what': 'missed_event', 'event': 'noPawsClause', 'label': 'Re-offer: No Paws Clause',
                  'name': 'No Paws Clause', 'mode': 'remove', 'section': fl.hexid(SEC_SCP), 'removed': keys,
                  'experimental': True}]
