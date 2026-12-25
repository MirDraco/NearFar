# NearFar 0.1.7 beta — Windows 11 x64

**원격으로 보는 화면, 로컬 모니터에는 뜨지 않게.**
*Keep your remote session off your local monitors.*

NearFar switches the same Windows PC between saved local monitor layouts and a virtual display. Python is not required. Remote mode needs the official virtual display driver, installed separately; Setup checks for it and links to the download. The same app supports Korean and English. NearFar does not include a remote-access client or server.

## 첫 설치 / First install

1. 원격 화면만 활성화된 상태라면 먼저 물리 모니터로 돌아오고, 실행 중인 화면 전환 앱을 종료하세요. / Restore your local monitor layout and quit any open display-switching app before first installing the driver.
2. `NearFar-Setup-0.1.7.exe`를 일반 실행하세요. Program Files에 설치하려면 Windows 관리자 승인이 필요합니다. 드라이버가 준비되지 않았다면 안내 페이지에서 **공식 VDD 받기**를 눌러 설치한 뒤 **다시 확인**을 누르세요. / Open Setup normally, not with “Run as administrator.” Windows requests approval for Program Files. If the driver is not ready, select **Get the official driver**, install it, then select **Check again**.
3. 완료 화면에서 원격 화면 준비 여부와 실제 로컬 모니터 배치를 확인하세요. 준비되지 않았다면 완료 화면의 설치 로그 경로와 `%WINDIR%\INF\setupapi.dev.log`에서 실패 이유를 확인하세요. / Check the final readiness message and your local monitor layout. If the virtual display is not ready, see the Setup log path on the final page and `%WINDIR%\INF\setupapi.dev.log`.
4. **원격 화면 준비 완료**가 뜬 경우에만 원격 도구로 실제 화면이 보이는지 먼저 확인한 뒤 **원격**을 선택하세요. 보이면 30초 안에 유지하세요. / Proceed only after **Remote display ready**; verify your remote connection before selecting **Remote** and keep the change within 30 seconds.

## 원격 화면이 준비되지 않을 때 / Remote display is not ready

- 장치 관리자 → **디스플레이 어댑터**에서 `Virtual Display Driver`를 찾아 **속성 → 드라이버**의 공급자 `MikeTheTech`와 **일반**의 장치 상태를 확인하세요. `Parsec Virtual Display Adapter`가 있더라도 별도의 장치입니다. / Look for `Virtual Display Driver` with provider `MikeTheTech`. The Parsec adapter is separate; leave it installed.
- VDD가 없거나 오류가 표시되면, 설치 완료 화면의 문구와 설치 로그의 `MttVDD device check` / `VDD helper` / `VDD original-user` 항목을 기록하세요. 완료 화면을 닫았다면 테스트 PC의 `%TEMP%`에서 설치한 시간에 해당하는 `Setup Log … .txt`를 찾을 수 있습니다. / Record the final message and `MttVDD device check`, `VDD helper` or `VDD original-user` log lines. If you closed Setup, look for the matching `Setup Log … .txt` in `%TEMP%` on the test PC.
- 설치가 시도된 경우 `%WINDIR%\INF\setupapi.dev.log`의 같은 시간대에서 `MttVDD.inf` 또는 `Root\MttVDD` 관련 오류를 확인하세요. 공유할 때는 개인 경로를 가리세요. 원인 확인을 위해 드라이버나 복구 파일을 삭제할 필요는 없습니다. / If Windows attempted the installation, check the same time window in `setupapi.dev.log` for MttVDD. Redact personal paths before sharing. Do not remove drivers or recovery files to diagnose the failure.

## 테스트 범위 / Test scope

This is a beta, not a claim of hardware compatibility on all Windows installations. Run first-install acceptance on a physical Windows 11 x64 PC that has never had MttVDD, using default Windows security settings. Do not change signature enforcement or trust settings to make a failing install pass. If installation is rejected, keep local output enabled and record the exact Windows error.

이 베타의 설치 파일과 앱 EXE는 코드 서명되지 않았습니다. 보안 경고나 정책 차단이 발생하면 우회하거나 인증서를 추가하지 마세요. / This beta's Setup and app EXEs are unsigned. Do not bypass security warnings or import certificates to make the test pass.

- On a clean test PC: check UAC cancellation, the driver guide appears when MttVDD is missing, **Check again** succeeds after installing the official driver, the guide is skipped on a second run, no automatic reboot, exact local layout preservation, and uninstall (shared driver and user data remain). Confirm that a blocked or incomplete install does not report remote readiness. Review logs for personal paths before sharing.
- On a test PC with one eligible `Root\MttVDD` record and no bound driver: check that Setup reports the unbound device, does not change the existing node, and does not report remote readiness until the official driver is installed. Do not create or remove devices to manufacture this state on a working PC.
- Confirm the expected `Root\MttVDD` device, problem code 0, a detected virtual monitor, and a successful actual remote/local round trip. Include timeout, app crash recovery, and remote reconnect/disconnect before calling the build production-ready.
- Display privacy is limited to Windows output while the virtual-only layout is active. This is not a PC lock, a guarantee against local access, encryption, or a control for physical monitor power.
