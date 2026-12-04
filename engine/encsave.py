# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Encrypted PS5 save images, for a PS5 that can't use Data Transfer (a jailbroken console, or one that won't pair).
EXPERIMENTAL. engine/app.py drives it (docs/API.md, "Encrypted PS5 saves"); this module holds the parts that need no
network, so the tests can check each of them on its own.

The player copies a GTA VI save off the PS5 over FTP, from /user/home/<user>/savedata_prospero/<TITLE>/: one encrypted
image per save, sdimg_SAVEDATASARC0000 to sdimg_SAVEDATASARC0014 for the manual saves and sdimg_sce_sdmemory for the
Autosave, each a PFS image (8 MiB for a manual save, 20 MiB for the Autosave). Save Garage has it decrypted (GarlicSaves
with the player's own sign-in, or the local worker), opens it in the editor as a file on this computer, and on export has
the edited save encrypted again, for the same account, as an image of the same size the player copies back over the
original with the game closed. No pairing and no Data Transfer.

What a PS5 needs, learned on a jailbroken PS5 on 2 Dec 2026 (Helm board, gta-main-45):
- The image must hold the save's own sce_sys: param.sfo, the 96-byte keystone, and icon0.png when there is one. Without
  the keystone the game says the data is corrupted and deletes it. So the whole decrypted folder of the source image
  is kept and goes back into the encrypt, with only the save file (and chives.dat's header time and room) changed.
- The account the image is signed for comes from param.sfo's ACCOUNT_ID field, in the byte order param.sfo keeps it.
  A user that was never activated for PSN (common on a jailbroken console) has 0000000000000000 there, and encrypting
  for zero is right for them. app.sfo_fields' '_account' fallback reads an all-zero ACCOUNT_ID as 5341564544415441
  ("SAVEDATA", the bytes that follow it), so it is never used here.
- Continue loads the newest save by the time in its ASAV header (offset 0x20, a u64 Unix time). The re-encode copies
  the header of the template it is given (chives.dat, xboxsave.encode and GarlicSaves alike), so the export sets the
  current time in that template and works out the header checksum (0x160) again; without it Continue would load the
  newer Autosave the game wrote since.
- The size and layout of the image come from chives.json, kept with the rest, and the result must have the size the
  image it came from had.
"""
import io
import json
import os
import re
import shutil
import struct
import time
import zipfile

import xboxsave

# the story saves' images, as the PS5 names them on its disk (the other images of the title, sdimg_SAVEDATAPlayer,
# sdimg_SAVEDATA00 and sdimg_SAVEDATASettingsProfileSettings, are profile and settings data and are left alone)
IMAGE_RE = re.compile(r'sdimg_(SAVEDATASARC[0-9]{4}|sce_sdmemory)')
AUTOSAVE_IMAGE = 'sdimg_sce_sdmemory'
PFS_MAGIC = struct.pack('<I', 20130315)          # 0x01332A0B at 0x08 of every PFS image (the PS4's too); PS5's version is 2
PFS_BLOCK = 0x10000                              # an image is a whole number of 64 KiB blocks
MAX_IMAGE = 32 * 1024 * 1024                     # an Autosave image is 20 MiB; nothing of a save is bigger
MAX_UPLOAD = 192 * 1024 * 1024                   # a zip of a whole title folder: 15 manual saves, the Autosave and more
MAX_ZIP_ENTRIES = 4096
KEYSTONE_SIZE = 96
ACCOUNT_RE = re.compile(r'[0-9A-Fa-f]{16}')      # an account ID as encrypt takes it: 16 hex digits, param.sfo's order
SFO_UTF8 = 0x204                                 # param.sfo's text format; ACCOUNT_ID is 0x004, 8 raw bytes


class EncSaveError(Exception):
    """A refusal, with the code the page shows (ERR in ui/app.js) and a detail for the job log."""

    def __init__(self, code, detail=''):
        super().__init__('%s %s' % (code, detail))
        self.code, self.detail = code, detail


def inner_name(image):
    """The save file inside an image: memory.dat for the Autosave, SARCnnnn for a manual save (as app.inner_name)."""
    return 'memory.dat' if image == AUTOSAVE_IMAGE else image.replace('sdimg_SAVEDATA', '')


# ---------------------------------------------------------------- what the player chose
def is_image(data):
    """Whether data looks like an encrypted PFS save image as it came off the PS5: the PFS magic at 0x08, and a whole
    number of 64 KiB blocks, at most MAX_IMAGE. The content stays encrypted: nothing more can be read without a key."""
    return (PFS_BLOCK <= len(data) <= MAX_IMAGE and len(data) % PFS_BLOCK == 0
            and bytes(data[8:12]) == PFS_MAGIC)


def _refuse_decrypted(name, data):
    """A file the editor's Open a save file takes (a decrypted save or a save in the game's container) is said to be one,
    rather than "not a save"."""
    if bytes(data[:4]) in (b'JSAV', b'ASAV') or bytes(data[:7]) == b'SLAYER1':
        raise EncSaveError('enc_decrypted', name)


def base_name(name):
    """The file's own name from what the browser sent (a folder pick sends "PPSA01547/sdimg_..."), never a path."""
    return str(name or '').replace('\\', '/').rstrip('/').rsplit('/', 1)[-1][:200]


def read_upload(name, data):
    """What the player chose: one encrypted image under its own name, or a zip of the title folder (or of anything
    holding its images). Returns {image name: bytes} of the story saves in it, in the order the game numbers them.
    Refuses, with a code the page explains, a file that is no image, an image renamed so it can't be told which save it
    is, a decrypted save (Open a save file takes those), a zip with no story save or with two copies of one."""
    if not 0 < len(data) <= MAX_UPLOAD:
        raise EncSaveError('enc_too_big', '%d bytes' % len(data))
    name = base_name(name)
    if bytes(data[:2]) == b'PK':
        return _read_zip(data)
    _refuse_decrypted(name, data)
    if not is_image(data):
        raise EncSaveError('enc_not_image', name)
    if not IMAGE_RE.fullmatch(name):
        raise EncSaveError('enc_bad_name', name)
    return {name: bytes(data)}


def _read_zip(data):
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
        infos = z.infolist()
    except (zipfile.BadZipFile, zipfile.LargeZipFile, ValueError, EOFError, NotImplementedError):
        raise EncSaveError('enc_not_image', 'not a usable zip') from None
    if len(infos) > MAX_ZIP_ENTRIES:
        raise EncSaveError('enc_not_image', 'too many entries')
    found, decrypted = {}, False
    for i in infos:
        if i.is_dir():
            continue
        n = base_name(i.filename)
        if n in ('memory.dat',) or re.fullmatch(r'SARC[0-9]{4}', n):
            decrypted = True                     # a decrypted save's folder: Open a save file is the way for it
        if not IMAGE_RE.fullmatch(n):
            continue
        if n in found:
            raise EncSaveError('enc_two_copies', n)
        if not 0 < i.file_size <= MAX_IMAGE:
            raise EncSaveError('enc_not_image', n)
        try:
            with z.open(i) as f:
                b = f.read(MAX_IMAGE + 1)
        except (zipfile.BadZipFile, ValueError, EOFError, NotImplementedError, RuntimeError, OSError):
            raise EncSaveError('enc_not_image', n) from None
        if not is_image(b):
            raise EncSaveError('enc_not_image', n)
        found[n] = b
    if not found:
        raise EncSaveError('enc_decrypted' if decrypted else 'enc_none', 'no story save image in the zip')
    return dict(sorted(found.items(), key=lambda kv: (kv[0] == AUTOSAVE_IMAGE, kv[0])))


# ---------------------------------------------------------------- param.sfo
def _sfo_entries(sfo):
    """param.sfo's entries: [(key, format, length, data offset)]. Raises EncSaveError('enc_bad_sfo') when it isn't one."""
    try:
        magic, _ver, kt, dt, n = struct.unpack_from('<4sIIII', sfo, 0)
        if magic != b'\0PSF' or n > 1024:
            raise ValueError
        out = []
        for i in range(n):
            ko, fmt, ln, _mx, do = struct.unpack_from('<HHIII', sfo, 20 + 16 * i)
            end = sfo.index(b'\0', kt + ko)
            out.append((sfo[kt + ko:end].decode('ascii'), fmt, ln, dt + do))
        return out
    except (struct.error, ValueError, UnicodeDecodeError):
        raise EncSaveError('enc_bad_sfo', 'param.sfo can not be read') from None


def account_of(sfo):
    """The account a save is signed for: param.sfo's ACCOUNT_ID, 8 bytes, as 16 hex digits in the order param.sfo keeps
    them (what Garlic.encrypt and LocalWorker.encrypt take). 0000000000000000 for a user never activated for PSN, which
    is the right account to encrypt for then. Never app.sfo_fields' '_account', which reads zero as "SAVEDATA"."""
    for key, fmt, ln, at in _sfo_entries(sfo):
        if key == 'ACCOUNT_ID':
            if fmt == SFO_UTF8 or ln != 8 or at + 8 > len(sfo):
                raise EncSaveError('enc_no_account', 'ACCOUNT_ID is not 8 bytes')
            return bytes(sfo[at:at + 8]).hex()
    raise EncSaveError('enc_no_account', 'param.sfo has no ACCOUNT_ID')


def with_account(sfo, account):
    """param.sfo with ACCOUNT_ID set to account (16 hex digits, param.sfo's order); nothing else changes. Used when the
    player signs the save for another account than the one it came from, so the image and its param.sfo agree."""
    account = checked_account(account)
    for key, fmt, ln, at in _sfo_entries(sfo):
        if key == 'ACCOUNT_ID' and fmt != SFO_UTF8 and ln == 8:
            out = bytearray(sfo)
            out[at:at + 8] = bytes.fromhex(account)
            return bytes(out)
    raise EncSaveError('enc_no_account', 'param.sfo has no ACCOUNT_ID')


def checked_account(account):
    """account as 16 lower-case hex digits, or EncSaveError('enc_bad_account')."""
    if not isinstance(account, str) or not ACCOUNT_RE.fullmatch(account.strip()):
        raise EncSaveError('enc_bad_account', 'an account ID is 16 hex digits')
    return account.strip().lower()


# ---------------------------------------------------------------- the ASAV header's time
def newer_header(asav, now=None):
    """The ASAV container (or just its 0x170-byte header and more) with the time at 0x20 set to now and the header checksum
    at 0x160 worked out again, so the game takes the save as its newest. The time is never set back: when this
    computer's clock is behind the save's own time, it becomes one second past that. A container whose checksum is wrong
    already is refused (enc_bad_checksum), and the new header is read back and checked. Returns (bytes, new time)."""
    try:
        h = xboxsave.parse_header(asav)
    except xboxsave.XboxSaveError as e:
        raise EncSaveError('enc_bad_template', e.detail) from None
    if not h.checksum_ok:
        raise EncSaveError('enc_bad_checksum', 'the header checksum of the save does not match')
    when = max(int(time.time() if now is None else now), h.time + 1)
    b = bytearray(asav)
    struct.pack_into('<Q', b, xboxsave.OFF_TIME, when)
    struct.pack_into('<I', b, xboxsave.OFF_CHECKSUM, xboxsave.header_checksum(bytes(b)))
    back = xboxsave.parse_header(bytes(b))
    if not back.checksum_ok or back.time != when or bytes(b[:xboxsave.OFF_TIME]) != bytes(asav[:xboxsave.OFF_TIME]):
        raise EncSaveError('enc_bad_checksum', 'the new header does not check out')
    return bytes(b), when


def _slayer_asav(chives):
    """Where the ASAV container sits in a chives.dat (the SLAYER1 wrapper xboxsave.unwrap_slayer reads): (start, size),
    or None."""
    if not chives.startswith(b'SLAYER1\0'):
        return None
    at = 12
    while at + 4 <= len(chives):
        nlen = struct.unpack_from('<I', chives, at)[0]
        at += 4 + nlen
        if at + 8 > len(chives):
            return None
        size = struct.unpack_from('<Q', chives, at)[0]
        at += 8
        if at + size > len(chives):
            return None
        if chives[at:at + 4] == b'ASAV':
            return at, size
        at += size
    return None


def newer_chives(chives, now=None):
    """chives.dat with its container's header made the newest (newer_header), changed in place: same size, same wrapper,
    only the time and the checksum differ. It is the template the re-encode copies its header from, at GarlicSaves and in
    the local worker alike. Returns (bytes, new time); EncSaveError('enc_no_template') without a container in it."""
    where = _slayer_asav(chives)
    if where is None or where[1] < xboxsave.HDR:
        raise EncSaveError('enc_no_template', 'chives.dat holds no save container')
    start, size = where
    head, when = newer_header(chives[start:start + xboxsave.HDR], now)
    out = bytearray(chives)
    out[start:start + xboxsave.HDR] = head
    return bytes(out), when


# ---------------------------------------------------------------- room for the re-pack (cloud download, CE-100028-1)
# GarlicSaves packs the edited JSAV back into the save file of the template in chives.dat. Every re-encrypted manual
# save seen on the owner's PS5 (Nov-Dec 2026) follows one rule: when the packed container fits the template's file it is
# written over it, LZ4-compressed as the game packs (the file keeps the template's length, as memory.dat does); when it
# doesn't, the JSAV goes in uncompressed, about 3.2 times the size the game writes. An edit that grows the save by even
# 240 bytes did it: SARC0006 went from 597,872 bytes to 1,886,384 (Nov 25) and kept that size on every later send-back,
# SARC0005 from 565,488 to 1,839,056. The save still loads in game, but its data is three times what param.sfo's
# SAVEDATA_BLOCKS planned for, and an edited save uploaded to PS Plus cloud storage then fails to download back with
# CE-100028-1 ("not enough free space", gta-main-50). So the template's file is given room for the edited save packed:
# zeros after the container's end, which the game ignores (it reads to the end the header names, 0x168). A template
# that already has more room than that loses the excess, so a save an older version inflated shrinks back on its next
# send-back as far as its container allows. The Autosave's memory.dat is a fixed 2 MiB file and is left alone; the local
# worker packs manual saves itself and ignores what follows the container.
SLOT_SLACK = 0x10000                             # at least 64 KiB more than the edited save packs to
SLOT_MARGIN = 16                                 # or a sixteenth more, for a packer a little less tight than ours


def packed_size(jsav):
    """The bytes a container holding jsav takes when it is packed as the game packs it: the header, the LZ4 block
    (xboxsave.lz4_compress, within about 2% of the game's and GarlicSaves' own on real saves) padded to 16 bytes, and
    the integrity trailer."""
    comp = len(xboxsave.lz4_compress(jsav))
    return xboxsave.HDR + comp + 16 - comp % 16 + xboxsave.TAG


def slot_for(jsav):
    """The file length a template should have so that jsav, packed, fits it with room to spare (a multiple of 16)."""
    need = packed_size(jsav)
    want = need + max(SLOT_SLACK, need // SLOT_MARGIN)
    return want + (-want % 16)


def roomy_chives(chives, jsav, inner):
    """chives.dat with its container's file sized for jsav packed (slot_for): zeros added after the file, or what lies
    past the container's own end cut down to that size. The container itself (up to the end its header names) is kept
    byte for byte, and the SLAYER1 entry's size says the new length. inner is the save file's name: memory.dat (the
    Autosave's fixed 2 MiB file) is never changed. Returns (chives.dat, the file length before, after); a chives.dat
    without a container, or one whose header doesn't add up, comes back as it was."""
    where = _slayer_asav(chives)
    if inner == 'memory.dat' or where is None:
        return chives, None, None
    start, size = where
    try:
        h = xboxsave.parse_header(chives[start:start + size])
    except xboxsave.XboxSaveError:
        return chives, size, size
    if h.autosave or not xboxsave.HDR < h.end <= size:
        return chives, size, size
    new = max(h.end, slot_for(jsav))
    if new == size:
        return chives, size, size
    asav = chives[start:start + min(size, new)] + bytes(max(0, new - size))
    return chives[:start - 8] + struct.pack('<Q', new) + asav + chives[start + size:], size, new


# ---------------------------------------------------------------- the decrypted folder
def sce_sys_problem(top):
    """Why a decrypted folder can't go back into an image, or None: it must hold sce_sys/param.sfo and the 96-byte
    sce_sys/keystone (a PS5 deletes a save without it as corrupted), and chives.dat (the template of the re-encode) and
    chives.json (the image's size and layout)."""
    sys_dir = os.path.join(top, 'sce_sys')
    if not os.path.isfile(os.path.join(sys_dir, 'param.sfo')):
        return 'enc_no_sfo'
    k = os.path.join(sys_dir, 'keystone')
    if not os.path.isfile(k) or os.path.getsize(k) != KEYSTONE_SIZE:
        return 'enc_no_keystone'
    if not os.path.isfile(os.path.join(top, 'chives.dat')):
        return 'enc_no_template'
    if not os.path.isfile(os.path.join(top, 'chives.json')):
        return 'enc_no_layout'
    return None


def image_size_of(top):
    """The size chives.json says the image had (original_image_size_bytes), or None."""
    try:
        with open(os.path.join(top, 'chives.json'), encoding='utf-8') as f:
            v = json.load(f).get('original_image_size_bytes')
        return v if isinstance(v, int) and v > 0 else None
    except (OSError, ValueError, AttributeError):
        return None


def build_workspace(source, image, jsav, account, work, now=None):
    """The encrypt input for an edited save: the source image's whole decrypted folder (source: its sce_sys with param.sfo,
    keystone and icon0.png, chives.json, chives.dat), copied into work/ws/<image>, with the save file replaced by jsav,
    chives.dat's header made the newest (newer_chives) and its file given room for jsav packed (roomy_chives), and, when
    account isn't the one param.sfo names, param.sfo's
    ACCOUNT_ID set to it. Zipped as app.encrypt_and_import zips a send-back: entries under "<image>/". Returns
    (zip path, {'time': the new header time, 'account', 'accountChanged'})."""
    problem = sce_sys_problem(source)
    if problem:
        raise EncSaveError(problem, 'in the decrypted copy')
    account = checked_account(account)
    ws_root = os.path.join(work, 'ws')
    if os.path.exists(ws_root):
        shutil.rmtree(ws_root)
    ws = os.path.join(ws_root, image)
    shutil.copytree(source, ws)
    with open(os.path.join(ws, inner_name(image)), 'wb') as f:
        f.write(jsav)
    with open(os.path.join(ws, 'chives.dat'), 'rb') as f:
        chives, when = newer_chives(f.read(), now)
    chives = roomy_chives(chives, jsav, inner_name(image))[0]
    with open(os.path.join(ws, 'chives.dat'), 'wb') as f:
        f.write(chives)
    sfo_path = os.path.join(ws, 'sce_sys', 'param.sfo')
    with open(sfo_path, 'rb') as f:
        sfo = f.read()
    changed = account_of(sfo) != account
    if changed:
        with open(sfo_path, 'wb') as f:
            f.write(with_account(sfo, account))
    z = os.path.join(work, image + '.zip')
    with zipfile.ZipFile(z, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for root, ds, fs in os.walk(ws):
            ds.sort()
            for f in sorted(fs):
                fp = os.path.join(root, f)
                zf.write(fp, os.path.relpath(fp, ws_root).replace(os.sep, '/'))
    return z, {'time': when, 'account': account, 'accountChanged': changed}


def check_result(path, size):
    """The encrypted image the encrypt gave back: a PFS image of exactly the size of the one the player opened (8 MiB for
    a manual save, 20 MiB for the Autosave), or EncSaveError('enc_size_changed')."""
    with open(path, 'rb') as f:
        head = f.read(16)
    got = os.path.getsize(path)
    if got != size or head[8:12] != PFS_MAGIC:
        raise EncSaveError('enc_size_changed', '%d bytes back, %d expected' % (got, size))
