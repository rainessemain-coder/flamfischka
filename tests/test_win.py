import ctypes

import pytest

from flamfisch import win


def test_vk_codes():
    assert win.vk_code("1") == 0x31
    assert win.vk_code("e") == ord("E")
    assert win.vk_code("F6") == 0x75
    assert win.vk_code("enter") == 0x0D
    assert win.vk_code("\\") == 0xDC
    with pytest.raises(ValueError):
        win.vk_code("nonsense")


def test_normalize_abs():
    assert win.normalize_abs(0, 0, 2560, 1440) == (0, 0)
    assert win.normalize_abs(2559, 1439, 2560, 1440) == (65535, 65535)
    nx, ny = win.normalize_abs(1280, 720, 2560, 1440)
    assert abs(nx - 32780) < 20 and abs(ny - 32790) < 30


def test_input_struct_size():
    # размер INPUT должен совпадать с WinAPI: 40 байт на x64, 28 на x86
    assert ctypes.sizeof(win.INPUT) == (40 if ctypes.sizeof(ctypes.c_void_p) == 8 else 28)


def test_windows_input_refuses_on_linux():
    if win.IS_WINDOWS:
        pytest.skip("на Windows создаётся по-настоящему")
    with pytest.raises(RuntimeError):
        win.WindowsInput()
