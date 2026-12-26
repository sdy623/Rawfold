"""Offline bilingual UI tests; never write the user's preferences or run the codec on their photos."""
import ast
import os
from pathlib import Path
import re
import string
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from lab import studio_i18n as messages


class Catalog(unittest.TestCase):
    def test_locale(self):
        for system in ('zh', 'zh-Hans-CN', 'zh-Hant-TW'):
            self.assertEqual(messages.initial(None, system), 'zh')
        for system in ('en-US', 'ja-JP', ''):
            self.assertEqual(messages.initial(None, system), 'en')
        self.assertEqual(messages.initial('zh', 'en-US'), 'zh')
        self.assertEqual(messages.initial('en', 'zh-CN'), 'en')
        self.assertEqual(messages.initial('invalid', 'ja'), 'en')

    def test_catalog(self):
        keys = set()
        for path in (ROOT / 'lab').glob('*.py'):
            for node in ast.walk(ast.parse(path.read_text(encoding='utf8'))):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == 'tr':
                    keys.add(ast.literal_eval(node.args[0]))
        self.assertEqual(keys, set(messages.EN))
        fields = lambda s: {k for _, k, _, _ in string.Formatter().parse(s) if k is not None}
        for src, dst in list(messages.EN.items()) + list(messages.SINGULAR.items()):
            self.assertTrue(dst)
            self.assertFalse(re.search('[一-鿿]', dst), src)
            self.assertLessEqual(fields(dst), fields(src))
            if fields(src):
                self.assertIn('0', fields(dst), src)

    def test_desktop(self):
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        from PySide6.QtCore import QSettings
        from PySide6.QtTest import QTest
        from lab import studio as s
        app = s.QApplication.instance() or s.QApplication([])
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ):
            os.environ.pop('RAWFOLD_LANG', None)
            preferences = QSettings(str(Path(tmp)/'preferences.ini'), QSettings.IniFormat)
            with patch.object(s, 'QSettings', wraps=QSettings, return_value=preferences) as settings:
                settings.NoError = QSettings.NoError
                s.configure_language('zh')
                window = s.Studio()
                window.show()
                self.assertEqual(window.nav['pack'].text(), '归档')

                def choose(menu, *_):
                    sub = next(a.menu() for a in menu.actions() if a.text() == 'Language / 语言')
                    return next(a for a in sub.actions() if a.text() == 'English')

                class Menu(s.QMenu):
                    exec = choose

                with patch.object(s, 'QMenu', Menu), patch.object(s.QMessageBox,'warning',side_effect=AssertionError('settings')), patch.object(s.QMessageBox,'information',side_effect=AssertionError('batch')):
                    window.settings()
                QTest.qWait(100)
                window = app.studio
                self.assertTrue(window.isVisible())
                self.assertEqual(s.preferred_language(), 'en')
                self.assertEqual(window.nav['pack'].text(), 'Archive')
                self.assertEqual(window.nav['verify'].text(), 'Verify')
                self.assertFalse(window.askRecycle)
                window.change('verify')
                sample = ROOT / 'lab/example/RPU771.CR2C.JPG'
                if not sample.exists():
                    sample = Path(tmp)/'中文 filename.CR2C.JPG'
                    sample.write_bytes(b'truncated')
                window.add([sample])
                QTest.qWait(250)
                self.assertEqual(window.paths, [sample])
                self.assertNotIn('1 files', window.summary.text())
                self.assertNotIn('1 archives', window.quick.meta.text())
                with patch.object(s.QMessageBox, 'information') as notify:
                    window.switch_language('zh')
                    notify.assert_called_once()
                self.assertEqual(window.paths, [sample])
                self.assertEqual(window.nav['pack'].text(), 'Archive')
                self.assertEqual(s.preferred_language(), 'zh')
                window.close()


if __name__ == '__main__':
    unittest.main()
