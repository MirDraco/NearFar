# <img src="assets/nearfar.svg" width="43" height="43" alt="" align="top"> NearFar (니어파)

[English](README.md) | **한국어**

원격으로 보는 화면, 로컬 모니터에는 뜨지 않게.

NearFar는 저장해 둔 모니터 배치와 원격용 가상 화면 사이를 전환하는 작은 Windows 11 유틸리티입니다. 원격 연결은 Parsec 같은 별도의 앱이 맡습니다.

![NearFar 로컬 모드](docs/local-ko.png)

> **베타 버전입니다.** 설치 파일에 코드 서명이 없어 Windows 경고가 나올 수 있습니다. 원격에서 돌아온 뒤 고주사율이 유지되는 것은 개발자의 실제 환경에서 확인했습니다. 다른 기기에서는 다르게 동작할 수 있습니다.

## 기능

- **로컬:** 저장한 모니터의 위치, 방향, 해상도, 주사율을 복원합니다.
- **원격:** 가상 화면만 켜고 모니터로 나가는 Windows 출력을 끕니다.
- 전환할 때마다 30초 안에 확인해야 하며, 확인하지 않으면 이전 배치로 돌아갑니다. 창이 비정상 종료돼도 별도 프로세스가 복구합니다.
- 다른 앱이 화면 구성을 바꾸면 되돌리도록 설정할 수 있습니다. NearFar가 실행 중일 때만 작동합니다.
- 한국어와 영어, 라이트와 다크 테마를 지원합니다.

## 설치

1. [Releases](https://github.com/MirDraco/NearFar/releases)에서 `NearFar-Setup-0.1.7.exe`를 받아 그냥 실행하세요. '관리자 권한으로 실행'은 쓰지 마세요.
2. 원격 모드에는 공식 [Virtual Display Driver](https://github.com/VirtualDrivers/Virtual-Display-Driver/releases/tag/26.12.3)가 필요합니다. 없으면 설치 프로그램이 받는 방법을 안내합니다. 드라이버를 설치한 뒤 **다시 확인**을 누르세요.
3. NearFar를 실행하세요. Python은 필요 없습니다.

받은 파일을 확인하려면 PowerShell에서 아래 명령을 실행하고, 결과를 릴리스 페이지의 SHA-256과 비교하세요.

```powershell
Get-FileHash .\NearFar-Setup-0.1.7.exe -Algorithm SHA256
```

NearFar에는 디스플레이 드라이버가 들어 있지 않으며, 드라이버를 설치하거나 바꾸지도 않습니다. 로컬 모드는 드라이버 없이도 쓸 수 있습니다.

## 사용법

1. Windows에서 모니터를 원하는 대로 배치하고 **현재 배치 저장**을 누르세요.
2. 원격 앱으로 접속해 화면이 잘 보이는지 확인하세요.
3. **원격**을 누르고, 화면이 보이면 30초 안에 **이 배치 유지**를 누르세요.
4. 모니터로 돌아오려면 **로컬**을 누르고 배치를 유지하세요.

창을 닫아도 트레이에서 계속 실행됩니다. 끝내려면 트레이 메뉴에서 **완전히 종료**를 고르세요.

Parsec을 쓴다면 Host > Resolution을 **Keep Host Resolution**으로 설정하는 것을 권장합니다.

## 한계

- NearFar는 Windows 화면 출력만 바꿉니다. PC를 잠그거나 모니터 전원을 제어하거나 부팅 화면을 가리지 않습니다.
- 다른 앱이나 Windows가 모니터를 잠시 다시 켤 수 있습니다. 보안 기능으로 여기지 마세요.
- 가상 화면은 한 개만 지원합니다.
- Windows가 저장된 배치를 받아들이지 않으면 오류를 표시하고 이전 배치로 돌아갑니다.

## 개인정보

NearFar에는 계정, 사용 통계 수집, 업데이트 확인 기능이 없으며, 앱 코드는 네트워크로 데이터를 보내지 않습니다. 배치, 설정, 로그는 PC에만 저장됩니다. 드라이버 받기 버튼은 브라우저에서 공식 다운로드 페이지를 엽니다.

## 문제 해결

- **원격을 누를 수 없을 때:** 장치 관리자에서 `Virtual Display Driver`가 오류 없이 표시되는지 확인하세요. Parsec 가상 디스플레이 어댑터는 다른 장치입니다.
- **돌아온 뒤 주사율이 낮을 때:** Windows에서 원하는 주사율로 바꾸고 **현재 배치 저장**을 누르세요.
- **그 밖의 문제:** **⋯ > 로그 열기**에서 로그를 확인하세요. 이슈에 올리기 전에 개인 경로를 지워 주세요.

설정은 `%LOCALAPPDATA%\NearFar`에 저장됩니다. 초기 버전이 쓰던 `%LOCALAPPDATA%\MirDisplaySwitch`에 저장된 배치가 있으면 그 폴더를 계속 사용합니다. 제거해도 저장된 배치와 디스플레이 드라이버는 남습니다.

## 소스에서 빌드하기

64비트 Windows와 tkinter가 포함된 Python 3.14가 필요합니다. 설치 파일을 만들려면 Visual Studio x64 C++ Build Tools, Windows SDK, [Inno Setup 6.7.4](https://jrsoftware.org/isinfo.php)도 필요합니다.

```text
python -m unittest discover -s tests
python -m pip install -r packaging/requirements-build.txt
python build_app.py
python installer/build.py --iscc <ISCC.exe 경로>
python installer/smoke.py --check-ui
```

테스트는 가짜 화면 데이터를 사용하며 실제 화면을 전환하지 않습니다. `python main.py`는 실제 앱을 엽니다.

## 기여

[CONTRIBUTING.md](CONTRIBUTING.md)를 참고하세요. 보안 문제는 [SECURITY.md](SECURITY.md)에 적힌 방법으로 비공개로 알려 주세요.

## 라이선스

NearFar는 [MIT 라이선스](LICENSE)로 배포됩니다. 함께 배포되는 외부 구성 요소의 고지는 [packaging/notices](packaging/notices)와 [installer/notices](installer/notices)에 있습니다. NearFar는 Parsec 및 Virtual Display Driver 프로젝트와 제휴 관계가 아닙니다.
