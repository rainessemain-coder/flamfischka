# ExoPanda-1080: временно включить 1920x1080 на основном мониторе и вернуть разрешение после игры.
# Запуск: ExoPanda-1080.bat (двойной клик). Параметр -ListOnly: только показать режимы, ничего не менять.
param([switch]$ListOnly)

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
$DM_PELSWIDTH = 0x80000; $DM_PELSHEIGHT = 0x100000; $DM_DISPLAYFREQUENCY = 0x400000
$CDS_TEST = 2
$results = @{ 0 = "OK"; 1 = "нужна перезагрузка"; -1 = "ошибка драйвера"; -2 = "режим не поддерживается"; -3 = "не удалось сохранить" }

$orig = [Disp]::Make()
if (-not [Disp]::EnumDisplaySettings($null, $ENUM_CURRENT, [ref]$orig)) { Write-Host "Не удалось прочитать текущий режим экрана"; exit 1 }
Write-Host ("Сейчас: {0}x{1} @ {2} Гц" -f $orig.dmPelsWidth, $orig.dmPelsHeight, $orig.dmDisplayFrequency)

# все режимы 1920x1080
$modes = @(); $i = 0; $m = [Disp]::Make()
while ([Disp]::EnumDisplaySettings($null, $i, [ref]$m)) {
    if ($m.dmPelsWidth -eq 1920 -and $m.dmPelsHeight -eq 1080 -and $m.dmBitsPerPel -ge 24) { $modes += $m }
    $i++; $m = [Disp]::Make()
}
$best = $modes | Sort-Object dmDisplayFrequency -Descending | Select-Object -First 1

$dpi = [Disp]::GetDpiForSystem()
$scale = [math]::Round($dpi / 96 * 100)
Write-Host ("Масштаб Windows: {0}%" -f $scale)

if ($ListOnly) {
    Write-Host ("Режимов 1920x1080: {0}{1}" -f $modes.Count, $(if ($best) { ", лучший " + $best.dmDisplayFrequency + " Гц" } else { "" }))
    exit 0
}

if (-not $best) {
    Write-Host ""
    Write-Host "Монитор не предлагает 1920x1080." -ForegroundColor Red
    Write-Host "Если разрешение монитора МЕНЬШЕ 1080p (например 1366x768, 1600x900):"
    Write-Host "  NVIDIA: Панель управления -> Управление параметрами 3D -> DSR - Факторы -> включить 1080p-фактор"
    Write-Host "  AMD:    Adrenalin -> Настройки -> Дисплей -> Virtual Super Resolution = Вкл"
    Write-Host "  После этого 1920x1080 появится в списке, и скрипт сможет его включить."
    Write-Host "Если разрешение БОЛЬШЕ: создайте пользовательское разрешение 1920x1080 в панели NVIDIA/AMD/Intel."
    Read-Host "Enter - выход"
    exit 1
}

$already = ($orig.dmPelsWidth -eq 1920 -and $orig.dmPelsHeight -eq 1080)
if (-not $already) {
    $best.dmFields = $DM_PELSWIDTH -bor $DM_PELSHEIGHT -bor $DM_DISPLAYFREQUENCY
    $test = [Disp]::ChangeDisplaySettings([ref]$best, $CDS_TEST)
    if ($test -ne 0) { Write-Host ("Режим не прошёл проверку: {0}" -f $results[$test]); Read-Host "Enter - выход"; exit 1 }
    # flags = 0: временно, без записи в реестр — после перезагрузки вернётся прежнее разрешение
    $r = [Disp]::ChangeDisplaySettings([ref]$best, 0)
    Write-Host ("Включено 1920x1080 @ {0} Гц: {1}" -f $best.dmDisplayFrequency, $results[$r]) -ForegroundColor Green
} else {
    Write-Host "Уже 1920x1080." -ForegroundColor Green
}

try {
    if ($scale -ne 100) {
        Write-Host ""
        Write-Host ("Масштаб {0}% - ExoPanda НЕ запустится. Поставьте 100% в открывшемся окне" -f $scale) -ForegroundColor Yellow
        Write-Host "(Масштаб и разметка -> 100%). Если Windows попросит выйти из системы - выйдите и запустите скрипт снова."
        Start-Process "ms-settings:display"
    }
    Write-Host ""
    Write-Host "Теперь запустите Roblox и ExoPanda. Roblox должен быть на ОСНОВНОМ мониторе." -ForegroundColor Cyan
    Read-Host "Закончили играть? Нажмите Enter, чтобы вернуть прежнее разрешение"
}
finally {
    if (-not $already) {
        $orig.dmFields = $DM_PELSWIDTH -bor $DM_PELSHEIGHT -bor $DM_DISPLAYFREQUENCY
        $r = [Disp]::ChangeDisplaySettings([ref]$orig, 0)
        Write-Host ("Разрешение возвращено ({0}x{1}): {2}" -f $orig.dmPelsWidth, $orig.dmPelsHeight, $results[$r])
    }
}
