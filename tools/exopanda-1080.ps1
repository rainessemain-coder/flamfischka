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
using System.Runtime.InteropServices;
public class Disp {
    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    public struct DEVMODE {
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
    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    public static extern bool EnumDisplaySettings(string deviceName, int modeNum, ref DEVMODE devMode);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    public static extern int ChangeDisplaySettings(ref DEVMODE devMode, int flags);
    [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
    [DllImport("user32.dll")] public static extern int GetDpiForSystem();
    public static DEVMODE Make() { DEVMODE d = new DEVMODE(); d.dmSize = (short)Marshal.SizeOf(typeof(DEVMODE)); return d; }
}
"@

[void][Disp]::SetProcessDPIAware()
$ENUM_CURRENT = -1
$FIELDS = 0x80000 -bor 0x100000 -bor 0x400000   # ширина | высота | частота
$CDS_TEST = 2
$results = @{ 0 = "OK"; 1 = "нужна перезагрузка"; -1 = "ошибка драйвера"; -2 = "режим не поддерживается"; -3 = "не удалось сохранить" }
$stateFile = Join-Path $PSScriptRoot "exopanda-1080.state.json"

function Pause-End([int]$code) {
    if (-not $NoPause) { Read-Host "Enter - закрыть" | Out-Null }
    exit $code
}

function Get-Current {
    $d = [Disp]::Make()
    if (-not [Disp]::EnumDisplaySettings($null, $ENUM_CURRENT, [ref]$d)) { throw "не удалось прочитать режим экрана" }
    return $d
}

function Get-Modes {
    $list = @(); $i = 0; $m = [Disp]::Make()
    while ([Disp]::EnumDisplaySettings($null, $i, [ref]$m)) {
        if ($m.dmBitsPerPel -ge 24) { $list += $m }
        $i++; $m = [Disp]::Make()
    }
    return $list
}

function Find-Mode([int]$w, [int]$h, [int]$hz) {
    $c = Get-Modes | Where-Object { $_.dmPelsWidth -eq $w -and $_.dmPelsHeight -eq $h }
    $exact = $c | Where-Object { $_.dmDisplayFrequency -eq $hz } | Select-Object -First 1
    if ($exact) { return $exact }
    return $c | Sort-Object dmDisplayFrequency -Descending | Select-Object -First 1
}

function Set-Mode($mode) {
    $mode.dmFields = $FIELDS
    $t = [Disp]::ChangeDisplaySettings([ref]$mode, $CDS_TEST)
    if ($t -ne 0) { return $t }
    return [Disp]::ChangeDisplaySettings([ref]$mode, 0)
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

$cur = Get-Current
$is1080 = ($cur.dmPelsWidth -eq 1920 -and $cur.dmPelsHeight -eq 1080)
Write-Host ("Сейчас: {0}x{1} @ {2} Гц" -f $cur.dmPelsWidth, $cur.dmPelsHeight, $cur.dmDisplayFrequency)

if ($ListOnly) {
    $m1080 = @(Get-Modes | Where-Object { $_.dmPelsWidth -eq 1920 -and $_.dmPelsHeight -eq 1080 })
    Write-Host ("Режимов 1920x1080: {0}; режим ExoPanda сейчас: {1}" -f $m1080.Count, $(if (Test-Path $stateFile) { "ВКЛ" } else { "выкл" }))
    [void](Show-Scale)
    exit 0
}

if (-not $On -and -not $Off) {
    # переключатель
    if ((Test-Path $stateFile) -and $is1080) { $Off = $true } else { $On = $true }
}

if ($On) {
    Write-Host "=== Режим ExoPanda: ВКЛЮЧЕНИЕ ===" -ForegroundColor Cyan
    if ($is1080) {
        Write-Host "Уже 1920x1080." -ForegroundColor Green
    } else {
        $target = Find-Mode 1920 1080 $cur.dmDisplayFrequency
        if (-not $target) {
            Write-Host "Монитор не предлагает 1920x1080." -ForegroundColor Red
            Write-Host "Монитор МЕНЬШЕ 1080p: включите NVIDIA DSR (Панель NVIDIA -> Параметры 3D -> DSR - Факторы)"
            Write-Host "  или AMD Virtual Super Resolution (Adrenalin -> Дисплей). Потом запустите снова."
            Write-Host "Монитор БОЛЬШЕ: создайте пользовательское разрешение 1920x1080 в панели NVIDIA/AMD/Intel."
            Pause-End 2
        }
        @{ width = $cur.dmPelsWidth; height = $cur.dmPelsHeight; hz = $cur.dmDisplayFrequency } |
            ConvertTo-Json | Set-Content -Path $stateFile -Encoding UTF8
        $r = Set-Mode $target
        if ($r -ne 0) {
            Remove-Item $stateFile -ErrorAction SilentlyContinue
            Write-Host ("Не удалось включить 1920x1080: {0}" -f $results[$r]) -ForegroundColor Red
            Pause-End 1
        }
        Write-Host ("Включено 1920x1080 @ {0} Гц" -f $target.dmDisplayFrequency) -ForegroundColor Green
    }
    $ok = Show-Scale
    Write-Host "Запускайте Roblox (на основном мониторе) и ExoPanda. Выключить режим: ExoPanda-OFF.bat" -ForegroundColor Cyan
    if ($ok -and -not $NoPause) { Start-Sleep -Seconds 3; exit 0 }
    Pause-End 0
}

if ($Off) {
    Write-Host "=== Режим ExoPanda: ВЫКЛЮЧЕНИЕ ===" -ForegroundColor Cyan
    $saved = $null
    if (Test-Path $stateFile) {
        try { $saved = Get-Content $stateFile -Raw | ConvertFrom-Json } catch {}
    }
    if ($saved) {
        $target = Find-Mode ([int]$saved.width) ([int]$saved.height) ([int]$saved.hz)
    } else {
        # не знаем, что было — берём максимальное (родное) разрешение монитора
        Write-Host "Прежнее разрешение не сохранено — возвращаю родное (максимальное)."
        $target = Get-Modes | Sort-Object { $_.dmPelsWidth * $_.dmPelsHeight }, dmDisplayFrequency -Descending |
            Select-Object -First 1
    }
    if ($target -and -not ($target.dmPelsWidth -eq $cur.dmPelsWidth -and $target.dmPelsHeight -eq $cur.dmPelsHeight -and
                           $target.dmDisplayFrequency -eq $cur.dmDisplayFrequency)) {
        $r = Set-Mode $target
        if ($r -ne 0) { Write-Host ("Не удалось вернуть разрешение: {0}. Поможет перезагрузка." -f $results[$r]) -ForegroundColor Red; Pause-End 1 }
    }
    Remove-Item $stateFile -ErrorAction SilentlyContinue
    if ($target) { Write-Host ("Возвращено {0}x{1} @ {2} Гц" -f $target.dmPelsWidth, $target.dmPelsHeight, $target.dmDisplayFrequency) -ForegroundColor Green }
    Write-Host "Если меняли масштаб Windows — верните его в Параметры -> Дисплей."
    if (-not $NoPause) { Start-Sleep -Seconds 3 }
    exit 0
}
