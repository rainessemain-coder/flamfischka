# ExoPanda-1080: включить / выключить режим 1920x1080 на основном мониторе для ExoPanda.
#   -On      запомнить текущее разрешение и включить 1920x1080
#   -Off     вернуть запомненное разрешение
#   (без параметров) переключить: если режим включён — выключить, иначе включить
#   -ListOnly  только показать режимы (ничего не меняет)
#   -NoPause   не ждать Enter (для автоматической проверки)
# Изменение временное (без записи в реестр): после перезагрузки вернётся обычное разрешение.
param([switch]$On, [switch]$Off, [switch]$ListOnly, [switch]$NoPause)

try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch {}

Add-Type -TypeDefinition @"
using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
public static class Disp {
    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    struct DEVMODE {
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 32)] public string dmDeviceName;
        public short dmSpecVersion; public short dmDriverVersion; public short dmSize; public short dmDriverExtra;
        public int dmFields;
        public int dmPositionX; public int dmPositionY; public int dmDisplayOrientation; public int dmDisplayFixedOutput;
        public short dmColor; public short dmDuplex; public short dmYResolution; public short dmTTOption; public short dmCollate;
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 32)] public string dmFormName;
        public short dmLogPixels; public int dmBitsPerPel; public int dmPelsWidth; public int dmPelsHeight;
        public int dmDisplayFlags; public int dmDisplayFrequency;
        public int dmICMMethod; public int dmICMIntent; public int dmMediaType; public int dmDitherType;
        public int dmReserved1; public int dmReserved2; public int dmPanningWidth; public int dmPanningHeight;
    }
    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    struct DISPLAY_DEVICE {
        public int cb;
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 32)] public string DeviceName;
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 128)] public string DeviceString;
        public int StateFlags;
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 128)] public string DeviceID;
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 128)] public string DeviceKey;
    }
    [DllImport("user32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    static extern bool EnumDisplaySettingsW(string deviceName, int modeNum, ref DEVMODE devMode);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    static extern int ChangeDisplaySettingsExW(string deviceName, ref DEVMODE devMode, IntPtr hwnd, int flags, IntPtr lParam);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    static extern bool EnumDisplayDevicesW(string device, int devNum, ref DISPLAY_DEVICE dd, int flags);
    [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
    [DllImport("user32.dll")] public static extern int GetDpiForSystem();

    static DEVMODE Make() { DEVMODE d = new DEVMODE(); d.dmSize = (short)Marshal.SizeOf(typeof(DEVMODE)); return d; }

    public static int DevModeSize() { return Marshal.SizeOf(typeof(DEVMODE)); }

    // имя основного монитора, например \\.\DISPLAY1 (null — не найден)
    public static string Primary() {
        for (int i = 0; i < 16; i++) {
            DISPLAY_DEVICE dd = new DISPLAY_DEVICE(); dd.cb = Marshal.SizeOf(typeof(DISPLAY_DEVICE));
            if (!EnumDisplayDevicesW(null, i, ref dd, 0)) break;
            if ((dd.StateFlags & 4) != 0) return dd.DeviceName;   // DISPLAY_DEVICE_PRIMARY_DEVICE
        }
        return null;
    }

    public static string Devices() {
        List<string> list = new List<string>();
        for (int i = 0; i < 16; i++) {
            DISPLAY_DEVICE dd = new DISPLAY_DEVICE(); dd.cb = Marshal.SizeOf(typeof(DISPLAY_DEVICE));
            if (!EnumDisplayDevicesW(null, i, ref dd, 0)) break;
            list.Add(dd.DeviceName + " [" + dd.DeviceString + "] flags=0x" + dd.StateFlags.ToString("X"));
        }
        return string.Join("; ", list.ToArray());
    }

    // {ширина, высота, частота} или null
    public static int[] Current(string dev) {
        DEVMODE d = Make();
        if (!EnumDisplaySettingsW(dev, -1, ref d)) return null;
        return new int[] { d.dmPelsWidth, d.dmPelsHeight, d.dmDisplayFrequency };
    }

    public static int LastError() { return Marshal.GetLastWin32Error(); }

    public static int[][] Modes(string dev) {
        List<int[]> list = new List<int[]>();
        DEVMODE d = Make();
        for (int i = 0; EnumDisplaySettingsW(dev, i, ref d); i++) {
            if (d.dmBitsPerPel >= 24) list.Add(new int[] { d.dmPelsWidth, d.dmPelsHeight, d.dmDisplayFrequency });
            d = Make();
        }
        return list.ToArray();
    }

    // 0 = OK; иначе код ChangeDisplaySettingsEx. Временно: без записи в реестр.
    public static int Set(string dev, int w, int h, int hz) {
        DEVMODE d = Make();
        d.dmPelsWidth = w; d.dmPelsHeight = h; d.dmDisplayFrequency = hz;
        d.dmFields = 0x80000 | 0x100000 | (hz > 0 ? 0x400000 : 0);
        int t = ChangeDisplaySettingsExW(dev, ref d, IntPtr.Zero, 2, IntPtr.Zero);   // CDS_TEST
        if (t != 0) return t;
        return ChangeDisplaySettingsExW(dev, ref d, IntPtr.Zero, 0, IntPtr.Zero);
    }
}
"@

[void][Disp]::SetProcessDPIAware()
$results = @{ 0 = "OK"; 1 = "нужна перезагрузка"; -1 = "ошибка драйвера"; -2 = "режим не поддерживается"; -3 = "не удалось сохранить"; -4 = "неверные параметры"; -5 = "неверный режим" }
$stateFile = Join-Path $PSScriptRoot "exopanda-1080.state.json"

function Pause-End([int]$code) {
    if (-not $NoPause) { Read-Host "Enter - закрыть" | Out-Null }
    exit $code
}

function Fmt($m) { return ("{0}x{1} @ {2} Гц" -f $m[0], $m[1], $m[2]) }

$dev = [Disp]::Primary()
$cur = [Disp]::Current($dev)
if (-not $cur) { $dev = $null; $cur = [Disp]::Current($null) }
if (-not $cur) {
    Write-Host ("Не удалось прочитать режим экрана (код {0})." -f [Disp]::LastError()) -ForegroundColor Red
    Write-Host ("Устройства: {0}" -f [Disp]::Devices())
    Write-Host ("Размер DEVMODE: {0}" -f [Disp]::DevModeSize())
    Pause-End 3
}
$modes = [Disp]::Modes($dev)
$is1080 = ($cur[0] -eq 1920 -and $cur[1] -eq 1080)
Write-Host ("Монитор: {0}. Сейчас: {1}" -f $(if ($dev) { $dev } else { "основной" }), (Fmt $cur))

function Find-Mode([int]$w, [int]$h, [int]$hz) {
    $c = @($modes | Where-Object { $_[0] -eq $w -and $_[1] -eq $h })
    if ($c.Count -eq 0) { return $null }
    $exact = $c | Where-Object { $_[2] -eq $hz } | Select-Object -First 1
    if ($exact) { return ,$exact }
    return ,($c | Sort-Object { $_[2] } -Descending | Select-Object -First 1)
}

function Show-Scale {
    $scale = [math]::Round([Disp]::GetDpiForSystem() / 96 * 100)
    if ($scale -ne 100) {
        Write-Host ("Масштаб Windows {0}% - ExoPanda НЕ запустится. Поставьте 100% в открывшемся окне." -f $scale) -ForegroundColor Yellow
        Write-Host "(Масштаб и разметка -> 100%. Если Windows попросит выйти из системы - выйдите.)"
        if (-not $NoPause) { Start-Process "ms-settings:display" }
        return $false
    }
    Write-Host "Масштаб Windows: 100%" -ForegroundColor Green
    return $true
}

if ($ListOnly) {
    $n1080 = @($modes | Where-Object { $_[0] -eq 1920 -and $_[1] -eq 1080 }).Count
    Write-Host ("Всего режимов: {0}, из них 1920x1080: {1}; режим ExoPanda: {2}" -f $modes.Count, $n1080,
                $(if (Test-Path $stateFile) { "ВКЛ" } else { "выкл" }))
    [void](Show-Scale)
    exit 0
}

if (-not $On -and -not $Off) {
    if ((Test-Path $stateFile) -and $is1080) { $Off = $true } else { $On = $true }
}

if ($On) {
    Write-Host "=== Режим ExoPanda: ВКЛЮЧЕНИЕ ===" -ForegroundColor Cyan
    if ($is1080) {
        Write-Host "Уже 1920x1080." -ForegroundColor Green
    } else {
        $target = Find-Mode 1920 1080 $cur[2]
        if (-not $target) {
            Write-Host "Монитор не предлагает 1920x1080." -ForegroundColor Red
            Write-Host "Монитор МЕНЬШЕ 1080p: включите NVIDIA DSR (Панель NVIDIA -> Параметры 3D -> DSR - Факторы)"
            Write-Host "  или AMD Virtual Super Resolution (Adrenalin -> Дисплей). Потом запустите снова."
            Write-Host "Монитор БОЛЬШЕ: создайте пользовательское разрешение 1920x1080 в панели NVIDIA/AMD/Intel."
            Pause-End 2
        }
        @{ width = $cur[0]; height = $cur[1]; hz = $cur[2] } | ConvertTo-Json | Set-Content -Path $stateFile -Encoding UTF8
        $r = [Disp]::Set($dev, $target[0], $target[1], $target[2])
        if ($r -ne 0) {
            Remove-Item $stateFile -ErrorAction SilentlyContinue
            Write-Host ("Не удалось включить 1920x1080: {0}" -f $results[$r]) -ForegroundColor Red
            Pause-End 1
        }
        Write-Host ("Включено {0}" -f (Fmt $target)) -ForegroundColor Green
    }
    $ok = Show-Scale
    Write-Host "Запускайте Roblox (на основном мониторе) и ExoPanda. Выключить режим: ExoPanda-OFF.bat" -ForegroundColor Cyan
    if ($ok -and -not $NoPause) { Start-Sleep -Seconds 3; exit 0 }
    Pause-End 0
}

if ($Off) {
    Write-Host "=== Режим ExoPanda: ВЫКЛЮЧЕНИЕ ===" -ForegroundColor Cyan
    $saved = $null
    if (Test-Path $stateFile) { try { $saved = Get-Content $stateFile -Raw | ConvertFrom-Json } catch {} }
    if ($saved) {
        $target = Find-Mode ([int]$saved.width) ([int]$saved.height) ([int]$saved.hz)
    } else {
        Write-Host "Прежнее разрешение не сохранено - возвращаю родное (максимальное)."
        $target = ,($modes | Sort-Object { $_[0] * $_[1] }, { $_[2] } -Descending | Select-Object -First 1)
    }
    if ($target -and -not ($target[0] -eq $cur[0] -and $target[1] -eq $cur[1] -and $target[2] -eq $cur[2])) {
        $r = [Disp]::Set($dev, $target[0], $target[1], $target[2])
        if ($r -ne 0) { Write-Host ("Не удалось вернуть разрешение: {0}. Поможет перезагрузка." -f $results[$r]) -ForegroundColor Red; Pause-End 1 }
    }
    Remove-Item $stateFile -ErrorAction SilentlyContinue
    if ($target) { Write-Host ("Возвращено {0}" -f (Fmt $target)) -ForegroundColor Green }
    Write-Host "Если меняли масштаб Windows - верните его в Параметры -> Дисплей."
    if (-not $NoPause) { Start-Sleep -Seconds 3 }
    exit 0
}
