"""Regression tests for the first-start path with a tiny synthetic game."""
import hashlib
import io
import json
from pathlib import Path
import tarfile
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile

import pack
from pad import Mapper, cycle_limit


class OfflineTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.script = self.base / pack.NAME
        self.code = (pack.HERE/"bootstrap.py").read_text(encoding="utf8")
        self.code = self.code.split('\ntry:\n    if sys.argv')[0]
        self.ns = {}
        self.code = self.code.replace("Path(sys.argv[1]).resolve()", "Path("+repr(str(self.script))+")")
        exec(compile(self.code, "bootstrap.py", "exec"), self.ns)
        self.source = self.base / "Machinarium"
        self.source.mkdir()
        self.ns["FILES"] = [
            dict(file=name, size=4, sha256=hashlib.sha256(b"file").hexdigest())
            for name in ("Machinarium.exe", "arch_win/test.jpg")]

    def populate(self, root):
        (root/"arch_win").mkdir(parents=True)
        for row in self.ns["FILES"]:
            (root/row["file"]).write_bytes(b"file")
        (root/"unrelated.sav").write_bytes(b"private")

    def test_no_game(self):
        with self.assertRaisesRegex(RuntimeError, r"Machinarium\.exe is missing\. Copy the installed GOG 6070-b game to ports/Machinarium/\."):
            self.ns["source"]()

    def test_english_installer_and_no_downloader(self):
        for name in ("launcher.sh", "bootstrap.py", "progress.py", "README.md"):
            text = (pack.HERE/name).read_text(encoding="utf8")
            self.assertNotRegex(text, "[\u0400-\u04ff]", name)
            if not name.endswith(".md"):
                self.assertNotRegex(text, r"\b(curl|wget|urllib|requests|socket|scp|ssh)\b", name)
        ui = (pack.HERE / "progress.py").read_text(encoding="utf8")
        for message in ("Checking game files", "Unpacking libraries", "Setup could not finish",
                        "Starting Machinarium", "Keep your console powered on."):
            self.assertIn(message, ui)

    def test_single_nested_folder(self):
        folder = self.source / "Collector's Edition"
        self.populate(folder)
        self.assertEqual(self.ns["source"](), folder)
        self.ns["check_game"](folder)
        self.populate(self.source/"duplicate")
        with self.assertRaisesRegex(RuntimeError, "Several"):
            self.ns["source"]()

    def test_copy_ignores_extras_and_preserves_original(self):
        self.populate(self.source)
        target = self.base/"out"
        self.ns["copy_game"](self.ns["source"](), target)
        self.assertEqual(sorted(x.name for x in target.rglob("*") if x.is_file()),
                         ["Machinarium.exe", "test.jpg"])
        self.assertEqual((self.source/"unrelated.sav").read_bytes(), b"private")
        self.ns["check_game"](self.source)

    def test_modified_same_size_and_missing_data(self):
        self.populate(self.source)
        resource = self.source/"arch_win/test.jpg"
        resource.write_bytes(b"fake")
        with self.assertRaisesRegex(RuntimeError, "Wrong file: arch_win/test.jpg"):
            self.ns["check_game"](self.source)
        resource.unlink()
        with self.assertRaisesRegex(RuntimeError, "Missing game file: arch_win/test.jpg"):
            self.ns["check_game"](self.source)

    def test_corrupt_bundle(self):
        self.ns.update(SIZE=7, BUNDLE=hashlib.sha256(b"payload").hexdigest())
        self.script.write_bytes(b"header\npayload")
        self.ns["verify_bundle"]()
        self.script.write_bytes(b"header\npayloae")
        with self.assertRaisesRegex(RuntimeError, "damaged"):
            self.ns["verify_bundle"]()

    def test_unsafe_archive(self):
        with zipfile.ZipFile(self.script, "w") as archive:
            archive.writestr("../escape", b"x")
        with self.assertRaisesRegex(RuntimeError, "Invalid archive path"):
            self.ns["unpack"](self.base/"out")
        self.assertFalse((self.base/"escape").exists())

    def test_existing_folder_is_preserved(self):
        self.ns["device"] = lambda: None
        self.ns["PROFILE"] = self.base
        (self.base / "wine").mkdir()
        runtime = self.ns["ROOT"]
        runtime.mkdir()
        original = runtime/"keep"
        original.write_bytes(b"unrelated")
        with self.assertRaisesRegex(RuntimeError, r"Unknown or older machinarium_07\. Rename it first\. Files left untouched\."):
            self.ns["install"]()
        self.assertEqual(original.read_bytes(), b"unrelated")

    def test_wine_space_on_first_start_and_retry(self):
        from unittest.mock import patch
        self.ns.update(device=lambda: None, PROFILE=self.base)
        with patch('shutil.disk_usage') as disk:
            disk.return_value.free = 639 * 1024 * 1024
            for _ in range(2):
                with self.assertRaisesRegex(RuntimeError, '640 MiB'):
                    self.ns['install']()
                self.assertFalse((self.base/'wine').exists())
                self.ns['ROOT'].mkdir(exist_ok=True)


    def test_wine_rejects_links_and_traversal(self):
        for name, kind in [('bin/sym',tarfile.SYMTYPE), ('bin/hard',tarfile.LNKTYPE),
                           ('lib/../../escape',tarfile.REGTYPE), ('other/file',tarfile.REGTYPE)]:
            buf = io.BytesIO()
            with tarfile.open(fileobj=buf, mode='w:xz') as a:
                entry = tarfile.TarInfo(name)
                entry.type = kind
                a.addfile(entry)
            buf.seek(0)
            with self.assertRaisesRegex(RuntimeError, 'Invalid'):
                self.ns['wine_files'](buf,self.base/'runtime')
        self.assertFalse((self.base/'escape').exists())

    def test_sources_export_and_refuse_overwrite(self):
        with zipfile.ZipFile(self.script,'w') as archive:
            archive.writestr('sources/launcher/pack.py', b'code')
            archive.writestr('licenses/Wine/LICENSE.txt', b'notice')
            archive.writestr('box64', b'program')
        self.ns.update(SIZE=self.script.stat().st_size,BUNDLE=pack.digest(self.script))
        self.ns['export_sources']()
        dest=self.base/'Machinarium-0.7-sources'
        self.assertEqual((dest/'sources/launcher/pack.py').read_bytes(), b'code')
        self.assertEqual((dest/'licenses/Wine/LICENSE.txt').read_bytes(), b'notice')
        self.assertFalse((dest/'box64').exists())
        with self.assertRaisesRegex(RuntimeError, 'already exists'):
            self.ns['export_sources']()

    def preview_files(self, original=None):
        self.ns.update(PROFILE=self.base, ART_SHA=pack.ART_SHA)
        self.assertEqual(pack.digest(pack.HERE/"menu.png"), pack.ART_SHA)
        with zipfile.ZipFile(self.script,"w") as archive:
            archive.write(pack.HERE/"menu.png","sources/launcher/menu.png")
        listing = self.base/"gamelist.xml"
        if original is not None:
            listing.write_bytes(original)
        return listing, self.base/"images"/(self.script.stem+"-image.png")

    def test_preview_fresh_and_repeat(self):
        listing, image = self.preview_files()
        self.ns["install_preview"]()
        self.assertEqual(pack.digest(image), pack.ART_SHA)
        game = ET.parse(listing).find("game")
        self.assertEqual(game.findtext("name"), "Machinarium")
        self.assertEqual(game.findtext("path"), "./"+pack.NAME)
        for tag in ("image","thumbnail"):
            self.assertEqual(game.findtext(tag), "./images/"+image.name)
        first = listing.read_bytes()
        self.ns["install_preview"]()
        self.assertEqual(first, listing.read_bytes())
        self.assertFalse(list(self.base.glob("ports-before-*.xml")))

    def test_preserve_other_games_and_history(self):
        other = '<game><path>./Machinarium.sh</path><name>Fav \u2665 &amp; co</name></game>'.encode()
        data = (b"<gameList><!-- <game/> -->"+other+b"<game><path>./Machinarium - R36S.sh</path>"
                b"<favorite>true</favorite><playcount>12</playcount><image/></game></gameList>")
        listing, image = self.preview_files(data)
        self.ns["install_preview"]()
        self.assertIn(other, listing.read_bytes())
        entries = ET.parse(listing).findall("game")
        self.assertEqual(len(entries), 2)
        self.assertEqual(entries[-1].findtext("favorite"), "true")
        self.assertEqual(entries[-1].findtext("playcount"), "12")
        self.assertEqual(entries[-1].findtext("image"), "./images/"+image.name)
        self.assertEqual(next(self.base.glob("ports-before-*.xml")).read_bytes(), data)

    def test_existing_preview_not_replaced(self):
        data = (b"<gameList><game><path>./Machinarium - R36S.sh</path>"
                b"<image>./custom.png</image></game></gameList>")
        listing, image = self.preview_files(data)
        image.parent.mkdir()
        image.write_bytes(b"my image")
        self.ns["install_preview"]()
        self.assertEqual(listing.read_bytes(), data)
        self.assertEqual(image.read_bytes(), b"my image")

    def test_invalid_list_is_preserved(self):
        listing, _ = self.preview_files(b"<gameList><game>")
        with self.assertRaises(ET.ParseError):
            self.ns["install_preview"]()
        self.assertEqual(listing.read_bytes(), b"<gameList><game>")

    def test_damaged_image_rejected(self):
        listing, image = self.preview_files()
        self.ns["ART_SHA"] = "0"*64
        with self.assertRaisesRegex(RuntimeError, "Invalid preview"):
            self.ns["install_preview"]()
        self.assertFalse(listing.exists())
        self.assertFalse(image.exists())

    def test_original_07_runtime_gets_preview_without_reinstall(self):
        old = b"<gameList>\n<game><path>./Another.sh</path></game>\n</gameList>"
        listing, image = self.preview_files(old)
        self.ns.update(device=lambda: None, check_runtime=lambda d: None)
        (self.base/"wine").mkdir()
        runtime = self.ns["ROOT"]
        self.populate(runtime/"gamedata")
        marker = runtime/".installed"
        marker.write_text(self.ns["ORIGINAL_07"])
        self.ns["install"]()
        self.assertEqual(marker.read_text(), self.ns["ORIGINAL_07"])
        self.assertEqual(len(ET.parse(listing).findall("game")), 2)
        self.assertEqual(pack.digest(image), pack.ART_SHA)

    def cursor_update(self):
        name = "native/mg07.so"
        old, new = b"old display", b"updated display"
        runtime = self.ns["ROOT"]
        for f in ("box64", "winebin64/bin/wine", "winebin64/bin/wineserver",
                  "native/xserver/Xvfb", "native/xserver/usr/bin/xkbcomp", "native/libGL.so.1",
                  "winebin64/share/wine/wine.inf", "winebin64/lib/libgcc_s.so.1", *pack.RUNTIME, name):
            (runtime/f).parent.mkdir(exist_ok=True, parents=True)
            (runtime/f).write_bytes(old)
        (runtime/"box64").chmod(0o755)
        (runtime/".installed").write_text(self.ns["PREVIEW_07"])
        with zipfile.ZipFile(self.script, "w") as z:
            z.writestr(name, new)
        self.ns.update(PROFILE=self.base, OLD_BRIDGE=hashlib.sha256(old).hexdigest(),
                       ADAPTERS={name: hashlib.sha256(new).hexdigest()},
                       BUNDLE=pack.digest(self.script), SIZE=self.script.stat().st_size)
        return runtime, runtime/name, self.base/"mg07-before-cursor.so.bak"

    def test_cursor_update_saves_original_and_survives_restart(self):
        folder, module, backup = self.cursor_update()
        for version in ("PREVIEW_07","ORIGINAL_07"):
            (folder/".installed").write_text(self.ns[version])
            module.write_bytes(b"old display")
            for _ in range(2):
                self.ns["check_runtime"](folder)
                self.assertEqual(module.read_bytes(), b"updated display")
                self.assertEqual(backup.read_bytes(), b"old display")
                self.assertEqual((folder/".installed").read_text(), self.ns[version])

    def test_cursor_update_rejects_bad_archive_and_custom_module(self):
        folder, module, backup = self.cursor_update()
        self.ns["BUNDLE"] = "0"*64
        with self.assertRaisesRegex(RuntimeError, "script is damaged"):
            self.ns["check_runtime"](folder)
        self.assertEqual(module.read_bytes(), b"old display")
        self.assertFalse(backup.exists())
        module.write_bytes(b"custom display")
        with self.assertRaisesRegex(RuntimeError, "Damaged component"):
            self.ns["check_runtime"](folder)
        self.assertEqual(module.read_bytes(), b"custom display")

    def test_cursor_update_preserves_unrelated_backup(self):
        folder, module, backup = self.cursor_update()
        backup.write_bytes(b"mine")
        with self.assertRaisesRegex(RuntimeError, "backup failed"):
            self.ns["check_runtime"](folder)
        self.assertEqual(module.read_bytes(), b"old display")
        self.assertEqual(backup.read_bytes(), b"mine")

    def test_private_launch(self):
        script = pack.source_text('launcher.sh').decode('ascii')
        self.assertIn('unshare --net --mount --pid', script)
        self.assertIn('--reuid=ark --regid=ark --init-groups --no-new-privs', script)
        self.assertNotIn('sudo', pack.source_text('game.txt').decode('ascii'))
        self.assertIn('MG_RING=0', pack.source_text('game.txt').decode('ascii'))


class Record:
    def __init__(self):
        self.events = []

    def position(self):
        return 320, 240, 0

    def key(self, name, down):
        self.events.append((name,down))

    def button(self, number, down):
        self.events.append((number,down))

    def move(self, x, y):
        self.events.append((x,y))


def mapping():
    return Mapper(Record(), json.loads((pack.HERE/'controls.json').read_text()))


class PortTests(unittest.TestCase):
    def test_select_x_cycle_persists_and_suppresses_inventory(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/'fps.mode'
            m=Mapper(Record(),mapping().cfg,path)
            for expect in ('0','30','60'):
                m.event(1,12,1,0)
                m.event(1,2,1,.1)
                m.event(1,2,1,.12)
                m.event(1,12,0,.3)
                m.event(1,2,0,.4)
                self.assertEqual(path.read_text().strip(),expect)
                self.assertEqual(m.p.events,[])
                self.assertTrue(m.tick(.9))
                m=Mapper(Record(),m.cfg,path)
            path.write_text('oops')
            self.assertEqual(cycle_limit(path),60)
            m.event(1,2,1,0)
            self.assertEqual(m.p.events,[(317,42)])

    def test_inventory_hint_and_cancel(self):
        m=mapping()
        m.event(1,2,1,0)
        m.event(1,2,0,.1)
        self.assertEqual(m.p.events,[(317,42)])
        m.event(1,3,1,.2)
        self.assertEqual(m.p.events[-1], (317,42))
        m.tick(.2)
        m.event(2,0,-32767,.3)
        m.tick(.4)
        self.assertIsNone(m.hint)
        m.event(2,0,0,.5)
        m.event(1,3,0,.5)
        m.event(1,3,1,1)
        m.tick(2.1)
        self.assertEqual(m.p.events[-1], (563,58))
        m.tick(2.7)
        self.assertEqual(m.p.events[-2:], [(1,True),(1,False)])

    def test_recenter_preserves_fine_motion(self):
        m=mapping()
        m.pos[:] = [239.6,121.3]
        m.sync_pointer((240,121))
        self.assertEqual(m.pos, [239.6,121.3])
        m.sync_pointer((320,240))
        self.assertEqual(m.pos, [320,240])
        m.event(1,3,1,1)
        m.event(1,2,1,1.4)
        self.assertIsNone(m.hint)

    def test_dpad_edges(self):
        m=mapping()
        m.tick(0)
        m.event(1,8,1,.01)
        m.event(1,11,1,.01)
        for i in range(1,140):
            m.tick(i*.04)
        self.assertEqual(m.pos,[639,0])

    def test_sticks(self):
        moves=[]
        for axis, value in ((0,32767),(2,32767),(0,3000),(3,-32767)):
            m=mapping()
            m.tick(0)
            m.event(2,axis,value,.01)
            for i in range(1,21):
                self.assertTrue(m.tick(i*.016))
            moves.append(m.pos)
        self.assertGreater(moves[0][0]-320,3*(moves[1][0]-320))
        self.assertGreater(moves[1][0],320)
        self.assertEqual(moves[2],[320,240])
        self.assertLess(moves[3][1],240)

    def test_buttons(self):
        m=mapping()
        for b in [1,0,13]:
            m.event(1,b,1,0)
            m.event(1,b,0,.2)
        self.assertEqual(m.p.events, [(1,True),(1,False),(3,True),(3,False),
                                      ('Escape',True),('Escape',False)])

    def test_combo(self):
        for a,b in [(12,13),(13,12)]:
            m=mapping()
            m.event(1,a,1,0)
            m.event(1,b,1,.1)
            self.assertTrue(m.tick(.2))
            self.assertFalse(m.tick(1))
            m.event(1,b,0,1.2)
            m.event(1,a,0,1.25)
            self.assertEqual(m.p.events,[])


if __name__ == "__main__":
    unittest.main()
