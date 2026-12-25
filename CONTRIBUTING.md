# Contributing

**English**

- Report bugs with the issue form. For larger changes, open an issue before you start.
- Run `python -m unittest discover -s tests` on 64-bit Windows before opening a pull request. The tests use fake display data. The policy test needs Visual Studio x64 C++ Build Tools and the Windows SDK.
- Add a test for each behavior change.
- Update both English and Korean text in `i18n_copy.py`, `README.md` and `README.ko.md`. If you only know one language, say so in the pull request.
- Running `python main.py` can change your real displays. Save your layout first.
- Contributions are released under the MIT License.

**한국어**

- 버그는 이슈 양식으로 알려 주세요. 큰 변경은 시작하기 전에 이슈로 먼저 이야기해 주세요.
- 풀 리퀘스트를 열기 전에 64비트 Windows에서 `python -m unittest discover -s tests`를 실행해 주세요. 테스트는 가짜 화면 데이터를 사용합니다. 판정 테스트에는 Visual Studio x64 C++ Build Tools와 Windows SDK가 필요합니다.
- 동작을 바꾸면 테스트도 추가해 주세요.
- `i18n_copy.py`, `README.md`, `README.ko.md`의 영어와 한국어 문구를 함께 고쳐 주세요. 한 언어만 안다면 풀 리퀘스트에 적어 주세요.
- `python main.py`는 실제 화면을 바꿀 수 있습니다. 먼저 배치를 저장하세요.
- 기여한 내용은 MIT 라이선스로 배포됩니다.
