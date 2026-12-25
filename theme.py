"""Every color, font and spacing value used by the NearFar window."""
import winreg

PALETTES = {
    'light': {'bg': '#F3F3F3', 'surface': '#FFFFFF', 'border': '#E5E5E5', 'text': '#1B1B1B',
              'muted': '#5F5F5F', 'error': '#C42B1C', 'accent': '#0067C0'},
    'dark': {'bg': '#202020', 'surface': '#2B2B2B', 'border': '#3D3D3D', 'text': '#FFFFFF',
             'muted': '#C8C8C8', 'error': '#FF99A4', 'accent': '#4CC2FF'},
}
SPACE = (4, 8, 12, 16, 24)
# Pixels at 100% scaling.
FONT_TITLE, FONT_BODY, FONT_SMALL = 20, 14, 12
_THEME_KEY = r'Software\Microsoft\Windows\CurrentVersion\Themes\Personalize'
_ACCENT_KEY = r'Software\Microsoft\Windows\CurrentVersion\Explorer\Accent'


def contrast(first, second):
    """WCAG contrast ratio of two #RRGGBB colors."""
    def luminance(color):
        parts = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        r, g, b = (v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in parts)
        return 0.2126 * r + 0.7152 * g + 0.0722 * b
    high, low = sorted((luminance(first), luminance(second)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def choose_accent(dark, palette):
    """Pick a readable Windows accent shade; AccentPalette runs from light to dark."""
    colors = PALETTES['dark' if dark else 'light']
    if isinstance(palette, bytes) and len(palette) >= 28:
        for index in (1, 0) if dark else (4, 5, 6):
            shade = '#' + palette[index * 4:index * 4 + 3].hex().upper()
            if min(contrast(shade, colors['bg']), contrast(shade, colors['surface'])) >= 4.5:
                return shade
    return colors['accent']


def choose_fonts(language, families):
    """Return (regular family, semibold family, semibold weight)."""
    names = ('맑은 고딕', 'Malgun Gothic') if language == 'ko' else ('Segoe UI Variable Text', 'Segoe UI')
    regular = next((n for n in names if n in families), names[-1])
    semibold = regular + ' Semibold'
    return (regular, semibold, 'normal') if semibold in families else (regular, regular, 'bold')


def _read(path, name):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
            return winreg.QueryValueEx(key, name)[0]
    except OSError:
        return None


def system_colors():
    """Colors for the current Windows app theme and accent."""
    dark = _read(_THEME_KEY, 'AppsUseLightTheme') == 0
    colors = dict(PALETTES['dark' if dark else 'light'])
    colors['accent'] = choose_accent(dark, _read(_ACCENT_KEY, 'AccentPalette'))
    return colors
