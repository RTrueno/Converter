<div align="center">

# Конвертер

**Минималистичный десктопный конвертер документов, таблиц Excel, изображений и валют в стиле Material You (Material 3)**

[![Windows](https://img.shields.io/badge/Windows-x64-0078D6?style=flat-square&logo=windows)](https://github.com/RTrueno)
[![macOS Intel](https://img.shields.io/badge/macOS-Intel%20x86__64-000000?style=flat-square&logo=apple)](https://github.com/RTrueno)
[![macOS Apple Silicon](https://img.shields.io/badge/macOS-Apple%20Silicon%20arm64-000000?style=flat-square&logo=apple)](https://github.com/RTrueno)
[![Python](https://img.shields.io/badge/Python-3.9%2B-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)

</div>

---

## Скриншоты

<div align="center">
<table>
  <tr>
    <td align="center"><b>Документы (Светлая · Фиалка)</b></td>
    <td align="center"><b>Таблицы Excel → PDF (Бирюза)</b></td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/docs.png" width="290" alt="Документы"></td>
    <td><img src="docs/screenshots/excel.png" width="290" alt="Таблицы Excel в PDF"></td>
  </tr>
  <tr>
    <td align="center"><b>Валюта (Тёмная · Океан)</b></td>
    <td align="center"><b>Настройки и палитры Material You</b></td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/currency.png" width="290" alt="Конвертер валют"></td>
    <td><img src="docs/screenshots/settings.png" width="290" alt="Настройки Material You"></td>
  </tr>
</table>
</div>

---

## Возможности

### Документы
* Взаимная конвертация **TXT**, **MD**, **HTML**, **DOCX**, **PDF** *(PDF — при наличии текстового слоя)*.
* Сохранение структуры: заголовки, абзацы, маркированные и нумерованные списки.
* Поддержка кириллицы при экспорте в PDF (системные TTF-шрифты).

### Таблицы Excel → PDF
* Конвертация **XLSX**, **XLSM** и **XLS** в **PDF**.
* Поддержка нескольких листов, объединённых ячеек, дат, процентов, числового выравнивания и переносов длинного текста.
* Повторяющаяся шапка таблицы на новых страницах, нумерация страниц и автоматическая обрезка пустых внешних строк/столбцов.
* Выбор ориентации PDF: **Авто** *(подбирается индивидуально для каждого листа по ширине таблицы)*, **Книжная** или **Альбомная**.

### Изображения
* Конвертация **JPG**, **PNG**, **WEBP**, **BMP**, **TIFF**, **GIF**, **ICO**.
* Учёт поворота из EXIF, корректная обработка прозрачности (альфа-канал на белый фон для JPG/BMP/GIF) и сборка многоразмерных ICO.

### Валюта
* Актуальные курсы через `open.er-api.com` (без API-ключа).
* Дисковое кэширование курсов — работает офлайн по последним сохранённым данным.
* Быстрый поиск валют по коду, русскому и английскому названию.

### Интерфейс в стиле Material You
* **Светлая и тёмная темы** (включая тёмную рамку окна в Windows 10/11).
* **Смена цвета оформления:** 7 готовых палитр (*Фиалка*, *Океан*, *Бирюза*, *Шалфей*, *Янтарь*, *Коралл*, *Слива*) и выбор **любого произвольного цвета** с автоматической генерацией тональной схемы в `OKLCH` и проверкой контраста WCAG.
* Сглаженная векторная графика (3×–4× supersampling на Pillow) и плавные анимации элементов.
* Пакетная обработка файлов и поддержка **перетаскивания файлов** прямо на приложение.
* Русский и английский языки интерфейса.

---

## Установка

### Windows
1. Скачайте **`Converter.exe`** из раздела **Releases**.
2. Запустите файл — установка и Python не требуются.
> При первом запуске Windows SmartScreen может показать предупреждение (файл без цифровой подписи) — нажмите **Подробнее → Выполнить в любом случае**.

### macOS (Intel и Apple Silicon M1–M4)
1. Скачайте и откройте нужный образ из раздела **Releases**:
   * **`Converter-macOS-AppleSilicon.dmg`** — для Mac на процессорах **Apple Silicon (M1 / M2 / M3 / M4)**
   * **`Converter-macOS-Intel.dmg`** — для Mac на процессорах **Intel**
2. Перетащите **`Converter`** в папку **Applications (Программы)**.
> При первом запуске, если macOS сообщит о неизвестном разработчике: нажмите по приложению **правой кнопкой (или Control + клик) → Открыть → Открыть**.

---

## Запуск и сборка из исходников

### Запуск через Python
```bash
pip install python-docx pypdf reportlab pillow openpyxl xlrd
python app.py
```

### Сборка исполняемого файла
* **Windows (`.exe`):** запустите `build_exe.bat` — готовый файл появится в `dist\Converter.exe`.
* **macOS Intel и Apple Silicon (`.dmg`):** сборка настроена автоматически в GitHub Actions ([`.github/workflows/build-mac.yml`](.github/workflows/build-mac.yml)) на раннерах `macos-15-intel` и `macos-15` (`arm64`).

---

## Структура проекта

| Файл | Назначение |
| :--- | :--- |
| `app.py` | Графический интерфейс Material You, анимации, обработка событий |
| `gfx.py` | Антиалиасинговый рендер фигур и иконок на Pillow |
| `theme.py` | Палитры Material You и генератор тональных схем в OKLCH |
| `docconv.py` | Конвертер документов (`TXT`, `MD`, `HTML`, `DOCX`, `PDF`) |
| `excelconv.py` | Конвертер таблиц Excel (`XLSX`, `XLSM`, `XLS`) в `PDF` |
| `imgconv.py` | Конвертер изображений (`JPG`, `PNG`, `WEBP`, `BMP`, `TIFF`, `GIF`, `ICO`) |
| `currency.py` | Загрузка, кэширование и расчёт курсов валют |
| `i18n.py` | Локализация интерфейса (`RU` / `EN`) |
| `store.py` | Сохранение настроек и кэша в профиле пользователя |
