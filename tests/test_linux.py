"""Linux handling: the write-while-game-runs guard (off by default on Linux in the web app,
which only read Windows tasklist) and Wine/Proton save-folder candidates."""
import os
import pathlib
import unittest

from vicecustom.core import localorigin


def _fake_proc(tmp, entries):
    """entries: {pid: cmdline bytes}. A comm file with a game name is always written too:
    the guard must ignore it (comm truncates names; only cmdline counts)."""
    proc = pathlib.Path(tmp) / 'proc'
    for pid, cmdline in entries.items():
        d = proc / str(pid)
        d.mkdir(parents=True)
        (d / 'cmdline').write_bytes(cmdline)
        (d / 'comm').write_text('vodka.exe\n')
    return proc


class RunningGameProcesses(unittest.TestCase):
    def test_cmdline_matches_including_wine_and_proton_paths(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            proc = _fake_proc(tmp, {
                101: b'Z:\\home\\u\\games\\vodka.exe\0--flag\0',
                102: b'/usr/bin/wine64\0C:\\Games\\VIctory\\game_scarlett_master.exe\0',
                103: b'python3\0script.py\0',                       # comm says vodka.exe; cmdline does not
                104: b'/opt/proton/run\0/home/u/Steam/whiplash.exe\0',
            })
            self.assertEqual(localorigin.running_game_processes(str(proc)),
                             ['game_scarlett_master.exe', 'vodka.exe', 'whiplash.exe'])

    def test_missing_proc_is_empty_and_case_insensitive(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(localorigin.running_game_processes(str(pathlib.Path(tmp) / 'nope')), [])
            proc = _fake_proc(tmp, {7: b'/games/VODKA.EXE\0'})
            self.assertEqual(localorigin.running_game_processes(str(proc)), ['vodka.exe'])


class WineCandidates(unittest.TestCase):
    def _prefix(self, tmp, *parts):
        p = pathlib.Path(tmp).joinpath(*parts)
        p.mkdir(parents=True, exist_ok=True)
        return p

    def test_wineprefix_and_compatdata_candidates(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            home = self._prefix(tmp, 'home')
            pfx = self._prefix(tmp, 'compat', '1493710', 'pfx')
            win = pfx / 'drive_c' / 'users' / 'steamuser'
            (win / 'AppData' / 'Local' / 'victory' / 'data').mkdir(parents=True)
            (win / 'AppData' / 'Roaming' / 'app.skuza.vodka' / 'data').mkdir(parents=True)
            wineprefix = self._prefix(tmp, 'myprefix')
            wu = wineprefix / 'drive_c' / 'users' / 'alice'
            (wu / 'AppData' / 'Local' / 'whiplash' / 'data').mkdir(parents=True)
            env = {'HOME': str(home), 'STEAM_COMPAT_DATA_PATH': str(pfx.parent),
                   'WINEPREFIX': str(wineprefix)}
            cands = [(plat, str(p)) for plat, p in localorigin.default_candidates(env=env)]
            self.assertIn(('victory', str(win / 'AppData' / 'Local' / 'victory' / 'data' / '7952987A')), cands)
            self.assertIn(('vodka', str(win / 'AppData' / 'Roaming' / 'app.skuza.vodka' / 'data' / '7952987A')), cands)
            self.assertIn(('whiplash', str(wu / 'AppData' / 'Local' / 'whiplash' / 'data' / '7952987A')), cands)

    def test_env_overrides_kept_and_first(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            env = {'HOME': tmp, 'VODKA_DATA_DIR': '/x/vodka-data', 'VICTORY_DATA_DIR': '/y/victory-data',
                   'WHIPLASH_DATA_DIR': '/z/whiplash-data', 'VICTORY_HOME': '/h/victory-home'}
            cands = localorigin.default_candidates(env=env)
            self.assertEqual(cands[0], ('vodka', pathlib.Path('/x/vodka-data/7952987A')))
            self.assertIn(('victory', pathlib.Path('/y/victory-data/7952987A')), cands)
            self.assertIn(('victory', pathlib.Path('/h/victory-home/data/7952987A')), cands)
            self.assertIn(('whiplash', pathlib.Path('/z/whiplash-data/7952987A')), cands)


if __name__ == '__main__':
    unittest.main()
