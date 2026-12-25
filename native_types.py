"""Checked, self-contained Windows CCD and GDI layouts (no DLL loads on import)."""
import ctypes as C
from ctypes import wintypes as W


class LUID(C.Structure):
    _fields_ = [('LowPart', W.DWORD), ('HighPart', W.LONG)]


class POINT(C.Structure):
    _fields_ = [('x', W.LONG), ('y', W.LONG)]


class RATIONAL(C.Structure):
    _fields_ = [('Numerator', W.UINT), ('Denominator', W.UINT)]


class REGION(C.Structure):
    _fields_ = [('cx', W.UINT), ('cy', W.UINT)]


class SOURCE(C.Structure):
    _fields_ = [('adapterId', LUID), ('id', W.UINT), ('modeInfoIdx', W.UINT), ('statusFlags', W.UINT)]


class TARGET(C.Structure):
    _fields_ = [('adapterId', LUID), ('id', W.UINT), ('modeInfoIdx', W.UINT),
                ('outputTechnology', W.UINT), ('rotation', W.UINT), ('scaling', W.UINT),
                ('refreshRate', RATIONAL), ('scanLineOrdering', W.UINT),
                ('targetAvailable', W.BOOL), ('statusFlags', W.UINT)]


class PATH(C.Structure):
    _fields_ = [('sourceInfo', SOURCE), ('targetInfo', TARGET), ('flags', W.UINT)]


class SIGNAL(C.Structure):
    _fields_ = [('pixelRate', C.c_ulonglong), ('hSyncFreq', RATIONAL), ('vSyncFreq', RATIONAL),
                ('activeSize', REGION), ('totalSize', REGION), ('additionalSignalInfo', W.UINT),
                ('scanLineOrdering', W.UINT)]


class SOURCE_MODE(C.Structure):
    _fields_ = [('width', W.UINT), ('height', W.UINT), ('pixelFormat', W.UINT), ('position', POINT)]


class MODE_DATA(C.Union):
    _fields_ = [('targetMode', SIGNAL), ('sourceMode', SOURCE_MODE)]


class MODE(C.Structure):
    _anonymous_ = ('data',)
    _fields_ = [('infoType', W.UINT), ('id', W.UINT), ('adapterId', LUID), ('data', MODE_DATA)]


class HEADER(C.Structure):
    _fields_ = [('type', W.UINT), ('size', W.UINT), ('adapterId', LUID), ('id', W.UINT)]


class TARGET_NAME(C.Structure):
    _fields_ = [('header', HEADER), ('flags', W.UINT), ('outputTechnology', W.UINT),
                ('edidManufactureId', W.WORD), ('edidProductCodeId', W.WORD),
                ('connectorInstance', W.UINT), ('friendlyName', W.WCHAR * 64),
                ('devicePath', W.WCHAR * 128)]


class SOURCE_NAME(C.Structure):
    _fields_ = [('header', HEADER), ('name', W.WCHAR * 32)]


class PREFERRED_MODE(C.Structure):
    _fields_ = [('header', HEADER), ('width', W.UINT), ('height', W.UINT), ('targetMode', SIGNAL)]


class DISPLAY(C.Structure):
    _fields_ = [('cb', W.DWORD), ('DeviceName', W.WCHAR * 32), ('DeviceString', W.WCHAR * 128),
                ('StateFlags', W.DWORD), ('DeviceID', W.WCHAR * 128), ('DeviceKey', W.WCHAR * 128)]


class DEVMODE(C.Structure):
    _fields_ = [('dmDeviceName', W.WCHAR * 32), ('dmSpecVersion', W.WORD),
                ('dmDriverVersion', W.WORD), ('dmSize', W.WORD), ('dmDriverExtra', W.WORD),
                ('dmFields', W.DWORD), ('dmPosition', POINT), ('dmDisplayOrientation', W.DWORD),
                ('dmDisplayFixedOutput', W.DWORD), ('dmColor', W.SHORT), ('dmDuplex', W.SHORT),
                ('dmYResolution', W.SHORT), ('dmTTOption', W.SHORT), ('dmCollate', W.SHORT),
                ('dmFormName', W.WCHAR * 32), ('dmLogPixels', W.WORD), ('dmBitsPerPel', W.DWORD),
                ('dmPelsWidth', W.DWORD), ('dmPelsHeight', W.DWORD), ('dmDisplayFlags', W.DWORD),
                ('dmDisplayFrequency', W.DWORD), ('dmICMMethod', W.DWORD), ('dmICMIntent', W.DWORD),
                ('dmMediaType', W.DWORD), ('dmDitherType', W.DWORD), ('dmReserved1', W.DWORD),
                ('dmReserved2', W.DWORD), ('dmPanningWidth', W.DWORD), ('dmPanningHeight', W.DWORD)]


INVALID_MODE = 0xffffffff
QDC_ALL_PATHS = 1
QDC_ONLY_ACTIVE_PATHS = 2
SDC_USE_SUPPLIED_DISPLAY_CONFIG = 0x20
SDC_VALIDATE = 0x40
SDC_APPLY = 0x80
SDC_SAVE_TO_DATABASE = 0x200
SDC_ALLOW_CHANGES = 0x400
