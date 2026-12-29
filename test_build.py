import unittest
from unittest.mock import patch
from pathlib import Path
import tempfile
import sys
import build_windows
import preferences
import organizer

class Packaging(unittest.TestCase):
    def test_frozen_command(self):
        with patch.object(sys,'frozen',True,create=True), patch.object(sys,'executable','D:/My App/CleanDesk.exe'):
            self.assertEqual(preferences.command(),'"D:/My App/CleanDesk.exe"')

    def test_samples_persist(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(organizer,'DEMO',Path(tmp)/'示例桌面'):
            organizer.prepare_demo()
            sample=organizer.DEMO/'续航对比.svg'
            self.assertTrue(sample.is_file())
            sample.unlink()
            organizer.prepare_demo()
            self.assertFalse(sample.exists())

    def test_bundle(self):
        args=build_windows.build_args()
        self.assertEqual(args.count('--add-data'),11)
        self.assertIn('--onefile',args)
