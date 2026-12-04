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
  Only the chosen slot's PostStateFlags integer is replaced in place; the post ID, every other slot and every byte of
  the section outside that integer are left exactly as the game wrote them. Applying the same choice twice changes
  nothing (a slot already at the chosen value is left alone).

RISK: tested in game. A user confirmed the edit re-opens the activity on a save already past the story (Chapter 4 or
later), where it normally can no longer be started; the forum method was reported on a Chapter 3 save (eversi1ver's
play-through). sk666 then played the re-offered task to the end on a PS5 and got the car and the garage (issue #68). Card gta-main-11, issues #29 and #68. Credit: eversi1ver and the GTA forum post whose author described
the "entry 89, 0 -> 1" method, and Kumima who wrote the steps up in issue #68.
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
     'name': '1010 x Grotti Collab'},
]
BY_KEY = {e['key']: e for e in EVENTS}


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


def read(b):
    """The missed events this save could re-offer (GET /api/completion's 'missedEvents'): for each, whether its post
    is in the save ('present'), its slot, its current PostStateFlags, and whether it is already at one of our values."""
    t = fl.Save(b).text(SEC)
    try:
        _, els = _posts(t)
    except (fl.FeatureError, ValueError, KeyError, IndexError):
        return {'feature': FEATURE, 'events': [], 'problem': 'layout_changed', 'risk': 'tested'}
    events = []
    for ev in EVENTS:
        idx, _, flags = _state(t, els, ev)
        present = idx is not None
        events.append({'key': ev['key'], 'name': ev['name'], 'post': fl.hexid(ev['post']), 'account': fl.hexid(ev['account']),
                       'slot': idx if present else ev['slot'], 'present': present, 'flags': flags if present else None,
                       'alreadyOn': bool(present and flags in MODES.values())})
    return {'feature': FEATURE, 'events': events, 'values': dict(MODES), 'default': DEFAULT_MODE, 'risk': 'tested'}


# ---------------------------------------------------------------- writing
def _pairs(t):
    """[(post id, flags)] of every slot: used to prove an edit changed only the slots it meant to."""
    _, els = _posts(t)
    return [(_post_id(t, s), int(t[slice(*_flags_span(t, s))])) for s in els]


def apply(b, choice):
    """choice: {event key: True | 'read' | 'delivered'} for each missed event to re-offer; True means the default mode
    ('read'). -> (new bytes, log). Writes exactly the event post's PostStateFlags, nothing else; a slot already at the
    chosen value is left as it is, so applying the same choice twice changes nothing."""
    choice = choice or {}
    if not isinstance(choice, dict):
        raise fl.FeatureError('bad_request')
    wanted = {}
    for key, val in choice.items():
        if not val:
            continue
        if key not in BY_KEY:
            raise fl.FeatureError('unknown_event')
        mode = DEFAULT_MODE if val is True else val
        if mode not in MODES:
            raise fl.FeatureError('bad_request')
        wanted[key] = mode
    if not wanted:
        return b, []
    s = fl.Save(b)
    t = s.text(SEC)
    posts_s, els = _posts(t)
    plans = []                                               # (event, index, (flags start, flags end), old, new)
    for key, mode in wanted.items():
        ev = BY_KEY[key]
        idx, span, old = _state(t, els, ev)
        if idx is None:
            raise fl.FeatureError('post_missing')            # the save predates the post: nothing to re-offer
        new = MODES[mode]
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
