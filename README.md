# <img src="assets/nearfar.svg" width="43" height="43" alt="" align="top"> NearFar

**English** | [한국어](README.ko.md)

Keep your remote session off your local monitors.

NearFar is a small Windows 11 utility that switches one PC between your saved monitor layout and a virtual display for remote sessions. It works alongside a remote desktop app such as Parsec, which you set up separately.

![NearFar in local mode](docs/local-en.png)

> **Beta.** The installer is not code-signed, so Windows may show a warning. Returning from remote with the high refresh rate intact has been confirmed on the developer's own setup. Other hardware may behave differently.

## Features

- **Local** restores your saved monitors: positions, rotation, resolution and refresh rate.
- **Remote** turns on only the virtual display and turns off Windows output to your monitors.
- Every switch must be confirmed within 30 seconds, or the previous layout returns. A separate process handles this even if the window crashes.
- Optionally restores your layout when another app changes it, while NearFar is running.
- English and Korean, light and dark themes.

## Install

1. Download `NearFar-Setup-0.1.7.exe` from [Releases](https://github.com/MirDraco/NearFar/releases) and open it normally, not with "Run as administrator".
2. Remote mode needs the official [Virtual Display Driver](https://github.com/VirtualDrivers/Virtual-Display-Driver/releases/tag/26.12.3). If it is missing, Setup shows how to get it. Install it, then select **Check again**.
3. Open NearFar. Python is not required.

To check the download, run this in PowerShell and compare the result with the SHA-256 on the release page:

```powershell
Get-FileHash .\NearFar-Setup-0.1.7.exe -Algorithm SHA256
```

NearFar does not include, install or change any display driver. Local mode works without it.

## Use

1. Arrange your monitors in Windows, then select **Save layout**.
2. Connect with your remote app and make sure it works.
3. Select **Remote**. If you can see the screen, select **Keep layout** within 30 seconds.
4. Select **Local** and keep the layout to return to your monitors.

Closing the window leaves NearFar in the notification area. Choose **Quit NearFar** there to exit.

With Parsec, setting Host > Resolution to **Keep Host Resolution** is recommended.

## Limits

- NearFar changes Windows display output only. It does not lock the PC, control monitor power or hide boot screens.
- Another app or Windows can briefly turn a monitor back on. Do not treat NearFar as a security boundary.
- Only one virtual display is supported.
- If Windows rejects the saved layout, NearFar reports an error and returns to the previous layout.

## Privacy

NearFar has no accounts, analytics or update checks, and its code sends no data over the network. Layouts, settings and logs stay on your PC. The driver button opens the official download page in your browser.

## Troubleshooting

- **Remote is unavailable:** check that Device Manager shows `Virtual Display Driver` without an error. The Parsec virtual display adapter is a different device.
- **The refresh rate is too low after returning:** set the rate you want in Windows, then select **Save layout**.
- **Anything else:** open **⋯ > Open logs**. Remove personal paths before sharing logs in an issue.

Settings are stored in `%LOCALAPPDATA%\NearFar`. Early versions used `%LOCALAPPDATA%\MirDisplaySwitch`, which is still used if it holds your saved layouts. Uninstalling keeps your layouts and the display driver.

## Build from source

You need 64-bit Windows and Python 3.14 with tkinter. The installer also needs Visual Studio x64 C++ Build Tools, the Windows SDK and [Inno Setup 6.7.4](https://jrsoftware.org/isinfo.php).

```text
python -m unittest discover -s tests
python -m pip install -r packaging/requirements-build.txt
python build_app.py
python installer/build.py --iscc <path to ISCC.exe>
python installer/smoke.py --check-ui
```

The tests use fake display data and do not switch your displays. Running `python main.py` opens the real app.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Report security problems privately as described in [SECURITY.md](SECURITY.md).

## License

NearFar is released under the [MIT License](LICENSE). Notices for bundled third-party components are in [packaging/notices](packaging/notices) and [installer/notices](installer/notices). NearFar is not affiliated with Parsec or the Virtual Display Driver project.
