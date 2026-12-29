import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
from contextlib import nullcontext
import preferences as prefs


class TestPreferences(unittest.TestCase):
    def setUp(self):
        self.entries = {"Other": "other"}
        class Registry:
            HKEY_CURRENT_USER = KEY_SET_VALUE = REG_SZ = 1
            def OpenKey(obj,*args):
                return nullcontext(self.entries)
            CreateKeyEx = OpenKey
            def QueryValueEx(obj,k,n):
                if n not in k:
                    raise FileNotFoundError
                return k[n],1
            def SetValueEx(obj,k,n,_,kind,value):
                k[n]=value
            def DeleteValue(obj,k,n):
                del k[n]
        for mock in (patch.dict(sys.modules,{"winreg": Registry()}),
                     patch.object(prefs,"os",type("Platform",(),{"name":"nt"})),
                     patch.object(prefs,"command",return_value="example")):
            mock.start()
            self.addCleanup(mock.stop)

    def test_off_by_default(self):
        self.assertFalse(prefs.startup_state())
        self.assertEqual(self.entries,{"Other":"other"})

    def test_roundtrip(self):
        prefs.set_startup(True)
        self.assertTrue(prefs.startup_state())
        prefs.set_startup(False)
        self.assertEqual(self.entries,{"Other":"other"})

    def test_conflict(self):
        self.entries["CleanDesk"]="elsewhere"
        for value in [True,False]:
            with self.assertRaises(OSError):
                prefs.set_startup(value)
        self.assertEqual(self.entries["CleanDesk"],"elsewhere")

    def test_marker(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory=Path(tmp)
            prefs.set_marker(directory,"close.tray",True)
            self.assertTrue((directory/"close.tray").is_file())
            prefs.set_marker(directory,"close.tray",False)
            self.assertFalse((directory/"close.tray").exists())
