"""Language preferences never touch saved display layouts or require a desktop."""
import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


class LanguageTests(unittest.TestCase):
    def test_explicit_preference_survives_restart_and_system_restores_os_default(self):
        import i18n
        self.assertTrue(hasattr(i18n, 'LanguagePreference'), 'missing preference storage')
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            with patch('i18n.system_language', return_value='ko'):
                initial = i18n.LanguagePreference(folder)
                self.assertEqual((initial.choice, initial.language), ('system', 'ko'))
                self.assertFalse(list(folder.iterdir()))
                initial.set('en')
                reopened = i18n.LanguagePreference(folder)
                self.assertEqual((reopened.choice, reopened.language), ('en', 'en'))
                reopened.set('system')
                self.assertEqual(i18n.LanguagePreference(folder).language, 'ko')
            (folder / 'language.json').write_text('not JSON', encoding='utf-8')
            self.assertEqual(i18n.LanguagePreference(folder).choice, 'system')

    def test_english_preserves_diagnostic_details_in_compound_controller_errors(self):
        import i18n
        self.assertTrue(hasattr(i18n, 'controller_text'), 'missing controller localization')
        raw = '가상 화면 준비 확인이 필요해요: MttVDD #42 / 복구 확인 필요: Windows의 실제 출력이 요청한 프로필과 다릅니다.'
        result = i18n.controller_text('en', raw)
        self.assertIn('MttVDD #42', result)
        self.assertIn('Windows', result)
        self.assertNotRegex(result, '[가-힣]')
        self.assertEqual(i18n.controller_text('ko', raw), raw)
        self.assertEqual(i18n.controller_text('en', 'New OS error 341'), 'New OS error 341')

    def test_timeout_status_preserves_reason_and_rollback_outcome_in_english(self):
        from i18n import controller_text
        self.assertEqual(controller_text('en', '확인 시간이 지나 이전 화면으로 복구했어요.'),
                         'Confirmation timed out. The previous layout was restored.')

    def test_korean_explains_missing_virtual_and_saved_physical_devices(self):
        from i18n import controller_text
        result = controller_text('ko', 'Exactly one available MttVDD monitor is required')
        self.assertRegex(result, '[가-힣]')
        self.assertIn('MttVDD', result)
        missing = controller_text('ko', 'Saved monitor is missing: DISPLAY#42')
        self.assertIn('DISPLAY#42', missing)
        self.assertRegex(missing, '[가-힣]')

    def test_missing_driver_copy_explains_official_install_and_automatic_recheck(self):
        from i18n_copy import text
        for language, phrases in (
                ('ko', ('공식 가상 디스플레이 드라이버', 'Virtual Driver Control', '설치', '자동으로 다시 확인', '화면은 바뀌지 않았습니다', 'Parsec')),
                ('en', ('official virtual display driver', 'Virtual Driver Control', 'install', 'check again automatically', 'No displays changed', 'Parsec'))):
            for phrase in phrases:
                with self.subTest(language=language, phrase=phrase):
                    self.assertIn(phrase, text(language, 'remote_device_missing'))

    def test_recovery_hint_names_the_current_button_in_both_languages(self):
        from i18n import controller_text
        from i18n_copy import text
        raw = '저장된 집 배치가 있으면 물리 화면 복구를 누르거나 Windows 디스플레이 설정을 열어 주세요.'
        self.assertIn(text('ko', 'recover'), controller_text('ko', raw))
        self.assertIn(text('en', 'recover'), controller_text('en', raw))

    def test_windows_display_language_uses_korean_only_for_korean_langids(self):
        self.assertIsNotNone(importlib.util.find_spec('i18n'), 'missing locale resolver')
        from i18n import system_language
        for langid, expected in ((0x0412, 'ko'), (0x0812, 'ko'), (0x0409, 'en'), (0x0411, 'en')):
            with self.subTest(langid=langid):
                self.assertEqual(system_language(langid), expected)
