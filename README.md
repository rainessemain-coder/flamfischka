# flamfisch — авторыбалка Fisch для Windows 10/11 и Linux (Sober)

Внешний макрос для Fisch (Roblox): на Windows работает с обычным клиентом Roblox,
на Linux — с [Sober](https://sober.vinegarhq.org/).
Работает только по экрану, как ExoPanda: делает скриншоты, распознаёт интерфейс и нажимает
мышь и клавиши через виртуальное устройство. В игру ничего не встраивается.

> ⚠️ Автоматизация может нарушать правила Roblox и Fisch. Используйте второй аккаунт и приватный сервер.

## Возможности
| Функция | Как работает |
|---|---|
| Auto Cast / Perfect Cast | держит кнопку и отпускает, когда полоска силы заполнена на ≥95% |
| Auto Shake | навигация по интерфейсу («\\» + Enter) без калибровки, либо поиск кнопки по шаблону |
| Auto Reel | каскадный регулятор держит ползунок над рыбой; режим `auto` работает с удочками **любого цвета** |
| Диагностика | лог `flamfisch.log`, **F9** — снимок экрана с разметкой в `debug_frames/` (пришлите его при проблемах) |
| Auto Totems | днём Sundial, потом наступает ночь, потом Aurora; ночью Aurora один раз; учитывает число тотемов |
| Auto Aquarium | раз в час кормит все 3 корма, докупает их, по желанию забирает награду; таймер переживает перезапуск |
| Защита от залипания | после N неудачных циклов подряд заново берёт удочку |
| Discord webhook | сводка каждые N минут, сообщения об ошибках |
| Панель | вкладки Dashboard / Automation / Settings / Log, горячие клавиши F6/F7/F8 |

## Windows 10/11 (быстрый старт)
1. Скачайте архив **flamfisch-windows**: GitHub → вкладка **Actions** → последний запуск
   `build-windows` → блок **Artifacts**. Распакуйте его в любую папку.
2. Запустите Roblox → Fisch. Подойдёт любое разрешение монитора и любой масштаб Windows:
   макрос работает в физических пикселях, а зоны вы выделяете сами на своём экране.
3. `check.bat` — проверка, `calibrate.bat` — выделить зоны, `start.bat` — панель.
4. Встаньте лицом к воде, нажмите **F6** (старт/стоп). **F7** — пауза, **F8** — выход.

Если Windows SmartScreen ругается на неизвестную программу: «Подробнее → Выполнить в любом случае».
Запуск из исходников: установите Python 3.12 с python.org, затем
`pip install -r requirements.txt` и `python -m flamfisch`.

Совет: играйте в оконном режиме без рамки или на весь экран. После калибровки не меняйте
размер окна Roblox и его положение — зоны привязаны к координатам экрана.

## Linux: установка
```bash
git clone <repo> && cd flamfischka
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
sudo apt install python3-tk     # или аналог для вашего дистрибутива — нужно для панели
```

Права на виртуальный ввод и горячие клавиши (один раз):
```bash
echo 'KERNEL=="uinput", GROUP="input", MODE="0660", OPTIONS+="static_node=uinput"' | sudo tee /etc/udev/rules.d/99-flamfisch-uinput.rules
sudo modprobe uinput && sudo udevadm control --reload && sudo udevadm trigger
sudo usermod -aG input $USER    # затем перелогиньтесь
```

Захват экрана:
- **X11** — работает сразу (mss);
- **Wayland на Hyprland, Sway и других wlroots** — установите `grim`;
- **Wayland на GNOME и KDE** — быстрого захвата нет. Запустите Sober через XWayland
  (`flatpak override --user --nosocket=wayland org.vinegarhq.Sober`) или войдите в X11-сессию.

Масштаб экрана — **100%**.

```bash
python -m flamfisch check       # проверка окружения
```

## Настройка (обе ОС)
```bash
cp config.example.yaml config.yaml
python -m flamfisch calibrate             # все зоны по очереди
python -m flamfisch calibrate reel        # только мини-игра
python -m flamfisch calibrate --image screenshot.png   # по готовому скриншоту
```
Калибровка по очереди просит показать в игре нужный элемент, делает снимок и даёт выделить зону
мышью или кликнуть по цвету:
1. **cast** — полоска силы заброса и её заполненный цвет;
2. **shake** — область, где появляется кнопка Shake, и сама кнопка (это шаблон);
3. **reel** — полоса мини-игры, цвет вашего ползунка и цвет рыбы;
4. **sky** — участок неба для определения дня и ночи (нужен тотемам);
5. **points** — именованные точки для рутин тотемов и аквариума (`food_1`, `use_point`…).

Проверка того, что видит макрос (кадры с разметкой сохраняются в `debug_frames/`):
```bash
python -m flamfisch debug reel
python -m flamfisch debug sky
```

Рутины тотемов и аквариума — это списки шагов в `config.yaml` (`key`, `click`, `wait`,
`click_template`, `repeat`…). Формат описан в `flamfisch/routines.py`.

## Запуск
```bash
python -m flamfisch          # панель
python -m flamfisch run      # без окна: F6 старт/стоп, F7 пауза, F8 выход
```
Встаньте лицом к воде, нажмите F6 и за 3 секунды переключитесь в игру.

## Тесты
```bash
pip install pytest && python -m pytest
```
Мини-игра проверяется на симуляторе физики полоски (`tests/sim.py`).
