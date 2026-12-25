"""NearFar presentation preferences, independent of display controller state."""
from __future__ import annotations

import ctypes
import os
import json
from pathlib import Path
from tempfile import NamedTemporaryFile


class LanguagePreference:
    def __init__(self, data_dir=None):
        self.path = Path(data_dir) / 'language.json' if data_dir is not None else None
        self.choice = 'system'
        if self.path:
            try:
                with self.path.open(encoding='utf-8') as stream:
                    record = json.loads(stream.read(1024))
                if isinstance(record, dict) and record.get('language') in ('en', 'ko'):
                    self.choice = record['language']
            except (OSError, ValueError):
                pass  # A missing or damaged UI preference must never block recovery.
        self.language = system_language() if self.choice == 'system' else self.choice

    def set(self, choice):
        if choice not in ('system', 'ko', 'en'):
            raise ValueError('Invalid language preference')
        if self.path:
            with NamedTemporaryFile(dir=self.path.parent, delete=False) as stream:
                temporary = Path(stream.name)
            try:
                temporary.write_text(json.dumps({'language': choice}), encoding='utf-8')
                temporary.replace(self.path)
            finally:
                temporary.unlink(missing_ok=True)
        self.choice = choice
        self.language = system_language() if choice == 'system' else choice


# Translate the injected controller's legacy Korean status strings at the UI
# boundary. Keep backend/OS diagnostics (device names, codes, paths) intact.
_CONTROLLER_EN = {
    '모드를 선택해 주세요. 첫 실행에서는 화면을 바꾸지 않아요.': 'Choose a mode. NearFar does not change displays on first launch.',
    '가상 화면 준비 확인이 필요해요: ': 'Check the virtual display: ',
    '확인되지 않은 전환을 복구 중이에요.': 'Restoring the layout from an unconfirmed change.',
    '이전 화면으로 복구했어요.': 'The previous layout was restored.',
    '주사율이 저장된 배치보다 낮아졌어요. 저장된 주사율은 그대로 두었어요. 현재 값을 쓰려면 배치를 직접 저장해 주세요.':
        'The refresh rate is lower than in the saved layout. The saved rate was kept. To use the current rate, save the layout yourself.',
    '주사율 변경 감지': 'Refresh rate changed',
    '선택한 모드를 유지해요.': 'Keeping the selected mode.',
    '파섹이 구성을 바꾸면 이 모드로 복원해요.': 'If Parsec changes the layout, NearFar will restore this mode.',
    '화면이 보이면 유지해 주세요. 확인하지 않으면 자동 복구돼요.': 'If you can see the screen, choose Keep layout. Otherwise the previous layout will be restored.',
    '물리 화면 복구를 누르거나 Windows 디스플레이 설정을 열어 주세요.': 'choose Restore monitors or open Windows display settings.',
    '혼합 화면 상태예요. 저장된 집 배치가 있으면 ': 'Mixed display layout. If you have a saved home layout, ',
    '설정 파일이 너무 큽니다: ': 'Settings file is too large: ',
    '다른 화면 전환이 진행 중입니다. 잠시 후 다시 시도해 주세요.': 'Another display change is in progress. Try again shortly.',
    '화면 프로필 형식이 잘못되었습니다.': 'Invalid display profile format.',
    '선택 모드 설정 형식이 잘못되었습니다.': 'Invalid selected mode settings.',
    '독립 자동 복구 프로세스의 준비를 확인하지 못했습니다. 화면은 바꾸지 않았어요.': 'The independent rollback process did not report ready. No displays were changed.',
    '알 수 없는 화면 모드입니다.': 'Unknown display mode.',
    '진행 중인 전환을 먼저 확인하거나 취소해 주세요.': 'Confirm or revert the pending change first.',
    '집 화면 배치가 저장되지 않았어요. 먼저 물리 모니터를 켜고 배치를 저장해 주세요.': 'No home layout is saved. Enable your physical monitors and save the layout first.',
    'Windows의 실제 출력이 요청한 프로필과 다릅니다.': 'Windows output does not match the requested profile.',
    '복구 확인 필요: ': 'Check recovery: ',
    '확인할 전환이 없습니다.': 'There is no pending change to confirm.',
    '확인 시간이 지나 이전 화면으로 복구했어요.': 'Confirmation timed out. The previous layout was restored.',
    '화면 구성이 달라졌어요. 취소하거나 다시 전환해 주세요.': 'The display layout changed. Revert or try switching again.',
    '이전 화면 복구 결과를 확인하지 못했어요.': 'Could not verify that the previous layout was restored.',
    '다른 프로그램이 화면을 반복 변경해 모드 유지를 멈췄어요. 오류 기록을 확인해 주세요.': 'Mode guard paused because another app repeatedly changed the displays. Check the logs.',
    '선택 모드 재적용 결과가 다릅니다.': 'Windows output still differs from the selected mode after reapplying it.',
    '다른 프로그램의 화면 변경을 감지해 선택 모드로 되돌렸어요.': 'Another app changed the displays. NearFar restored the selected mode.',
    '전환을 확인한 다음 저장해 주세요.': 'Confirm the change before saving the layout.',
    '집 또는 원격 모드의 완전한 배치만 저장할 수 있어요.': 'Only a complete Home or Remote layout can be saved.',
    '현재 화면 배치를 저장했어요.': 'Current display layout saved.',
    '전환을 먼저 확인하거나 취소해 주세요.': 'Confirm or revert the change first.',
    '저장된 선택 모드가 없어요.': 'No selected mode has been saved.',
    '설치된 실행 파일 경로가 없어 자동 시작을 설정할 수 없어요.': 'Start at sign-in requires an installed executable.',
    '독립 복구 결과를 확인하지 못했습니다.': 'Could not verify the independent rollback.',
    '꺼짐': 'Off', '선택한 모드 유지 중': 'Watching', '새 배치를 저장했어요': 'New layout saved',
    '다른 프로그램의 화면 변경 확인 중': 'Checking external change', '반복 충돌로 일시 중지': 'Paused after conflicts',
    '선택 모드로 되돌렸어요': 'Selected mode restored', '재적용 대기 — ': 'Awaiting retry — ',
    '잠금 화면 또는 장치 접근 대기': 'Waiting for desktop or device', '앱 종료 — 모드 유지 중지': 'Stopped on exit',
    '현재 OS 출력 상태를 읽었습니다.': 'Windows display status updated.', '화면을 확인하고 확정하세요.': 'Check the screen and confirm the layout.',
    'Windows 트레이는 Windows에서만 사용할 수 있습니다.': 'The notification area requires Windows.',
    '트레이 초기화 시간이 초과되었습니다.': 'Tray initialization timed out.',
    '트레이 동작 전달 실패: ': 'Could not deliver tray action: ', '트레이 오류: ': 'Tray error: ',
    '트레이 메뉴를 만들지 못했습니다.': 'Could not create the tray menu.',
    'Windows 알림 영역에 아이콘을 등록하지 못했습니다.': 'Could not register the Windows notification icon.',
}


_BACKEND_KO = {
    '물리 화면 복구를 누르거나': '모니터 복구를 누르거나',  # Match the button label.
    'Exactly one available MttVDD monitor is required': '사용 가능한 MttVDD 가상 화면이 정확히 하나 있어야 합니다.',
    'Saved monitor is missing: ': '저장된 모니터를 찾을 수 없습니다: ',
    'Home profile must contain every connected physical monitor': '집 배치에 연결된 물리 모니터가 모두 있어야 합니다.',
    'Display topology kept changing': 'Windows 화면 구성이 계속 변경되고 있습니다.',
    'Windows denied access to the interactive desktop': 'Windows에서 데스크톱 접근을 거부했습니다.',
    'Active desktop metadata is unavailable': '현재 데스크톱 정보를 확인할 수 없습니다.',
    'Active topology does not exactly match requested mode': '현재 화면 배치가 요청한 모드와 일치하지 않습니다.',
    'Applied display profile did not match exact readback within 3 seconds': '3초 내에 Windows 출력이 요청한 배치와 일치하는지 확인하지 못했습니다.',
    'Cloned display sources are unsupported': '복제 모드인 화면은 지원하지 않습니다.',
    'No independent source assignment; clone unsupported': '각 화면에 별도 출력을 할당하지 못했습니다. 복제 모드는 지원하지 않습니다.',
}


def controller_text(language, message):
    if message:
        translations = _CONTROLLER_EN if language == 'en' else _BACKEND_KO
        if message in translations:
            return translations[message]
        for source in sorted(translations, key=len, reverse=True):
            message = message.replace(source, translations[source])
    return message


def system_language(langid: int | None = None) -> str:
    """Use the Windows UI language, not the regional formatting locale."""
    if langid is None:
        if os.name != 'nt':
            return 'en'
        try:
            get_language = ctypes.WinDLL('kernel32').GetUserDefaultUILanguage
            get_language.argtypes = []
            get_language.restype = ctypes.c_ushort
            langid = get_language()
        except (OSError, AttributeError):
            return 'en'
    return 'ko' if langid is not None and langid & 0x3ff == 0x12 else 'en'
