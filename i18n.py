"""Переводы интерфейса: русский и английский."""

LANGS = ("ru", "en")
LANG = "ru"

# ключ: (русский, английский)
STR = {
    "app_title": ("Конвертер", "Converter"),
    # меню и заголовки
    "menu_docs": ("Документы", "Documents"),
    "menu_excel": ("Таблицы Excel", "Excel"),
    "menu_photos": ("Фотографии", "Photos"),
    "menu_currency": ("Валюта", "Currency"),
    "sub_docs": ("Из одного формата в другой", "From one format to another"),
    "sub_excel": ("Конвертация таблиц в PDF", "Convert spreadsheets to PDF"),
    "sub_photos": ("Смена формата изображений", "Change the image format"),
    "sub_currency": ("Актуальные курсы валют", "Live exchange rates"),
    # настройки
    "settings": ("Настройки", "Settings"),
    "theme": ("Тема", "Theme"),
    "theme_light": ("Светлая", "Light"),
    "theme_dark": ("Тёмная", "Dark"),
    "accent_color": ("Цвет оформления", "Accent color"),
    "color_custom": ("Свой цвет", "Custom"),
    "color_pick_title": ("Выберите цвет оформления", "Choose an accent color"),
    "language": ("Язык", "Language"),
    "lang_ru": ("Русский", "Русский"),
    "lang_en": ("English", "English"),
    "support_author": ("Поддержать автора", "Support the author"),
    "support_sbp": ("СБП", "SBP (Fast Payment System)"),
    # файлы
    "pick_file": ("Выберите файлы", "Choose files"),
    "convert_to": ("Конвертировать в", "Convert to"),
    "convert": ("Конвертировать", "Convert"),
    "converting": ("Конвертирую…", "Converting…"),
    "show_folder": ("Показать в папке", "Show in folder"),
    "done": ("Готово", "Done"),
    "saved_one": ("Сохранено: {name}", "Saved: {name}"),
    "saved_many": ("Сохранено файлов: {n}", "Files saved: {n}"),
    "skipped_n": ("пропущено (уже в этом формате): {n}", "skipped (already in this format): {n}"),
    "failed_n": ("Не удалось: {n}", "Failed: {n}"),
    "ignored_n": ("Не подошли по формату: {n}", "Unsupported files ignored: {n}"),
    "dlg_folder": ("Куда сохранить", "Save to folder"),
    "file_missing": ("Файл не найден", "File not found"),
    "no_ext": ("без расширения", "no extension"),
    "unsupported": ("Формат «{ext}» не поддерживается. Подойдут: {list}.",
                    "The “{ext}” format isn't supported. Try: {list}."),
    "dlg_open": ("Выберите файлы", "Choose files"),
    "dlg_save": ("Сохранить как", "Save as"),
    "ft_docs": ("Документы", "Documents"),
    "ft_excel": ("Таблицы Excel", "Excel spreadsheets"),
    "ft_images": ("Изображения", "Images"),
    "ft_all": ("Все файлы", "All files"),
    "pdf_orientation": ("Ориентация PDF", "PDF orientation"),
    "opt_auto": ("Авто", "Auto"),
    "opt_portrait": ("Книжная", "Portrait"),
    "opt_landscape": ("Альбомная", "Landscape"),
    "unit_b": ("Б", "B"), "unit_kb": ("КБ", "KB"),
    "unit_mb": ("МБ", "MB"), "unit_gb": ("ГБ", "GB"),
    "generic_err": ("Что-то пошло не так: {e}", "Something went wrong: {e}"),
    # валюта
    "cur_amount": ("Сумма", "Amount"),
    "cur_from": ("Из", "From"),
    "cur_to": ("В", "To"),
    "cur_search": ("Поиск", "Search"),
    "cur_pick": ("Выберите валюту", "Choose a currency"),
    "cur_loading": ("Загружаю курсы…", "Loading rates…"),
    "cur_updated": ("Курсы на {date}", "Rates as of {date}"),
    "cur_stale": ("Нет сети. Курсы на {date}", "Offline. Rates as of {date}"),
    "cur_refresh": ("Обновить курсы", "Refresh rates"),
    "cur_invalid": ("Введите число", "Enter a number"),
    # ошибки конвертации
    "err_src_fmt": ("Этот формат исходного файла не поддерживается",
                    "This source format isn't supported"),
    "err_dst_fmt": ("Неизвестный формат результата", "Unknown target format"),
    "err_same": ("Нельзя сохранить поверх исходного файла",
                 "Can't overwrite the source file"),
    "err_read": ("Не удалось прочитать файл: {e}", "Couldn't read the file: {e}"),
    "err_write": ("Не удалось сохранить файл: {e}", "Couldn't save the file: {e}"),
    "err_empty": ("В файле нет текста для конвертации", "The file has no text to convert"),
    "err_perm": ("Нет доступа к файлу. Возможно, он открыт в другой программе",
                 "Access denied. The file may be open in another program"),
    "err_font": ("Для PDF не найден системный шрифт с кириллицей",
                 "No system font with Cyrillic support was found for PDF"),
    "err_pdf_pass": ("PDF защищён паролем", "The PDF is password-protected"),
    "err_pdf_scan": ("В PDF нет текстового слоя (похоже на скан) - читать нечего",
                     "The PDF has no text layer (looks like a scan), nothing to read"),
    "err_excel_empty": ("В книге Excel нет данных для конвертации",
                        "The Excel workbook has no data to convert"),
    "err_excel_pass": ("Файл Excel защищён паролем",
                       "The Excel file is password-protected"),
    "err_img_read": ("Не удалось открыть изображение: {e}", "Couldn't open the image: {e}"),
    "err_img_big": ("Изображение слишком большое", "The image is too large"),
    "err_net": ("Не удалось получить курсы. Проверьте интернет",
                "Couldn't load rates. Check your connection"),
}


def set_lang(lang):
    global LANG
    LANG = lang if lang in LANGS else "ru"


def T(key, **kw):
    s = STR[key][LANGS.index(LANG)]
    return s.format(**kw) if kw else s


def _ru_plural(n, one, few, many):
    m10, m100 = n % 10, n % 100
    if m10 == 1 and m100 != 11:
        return one
    if 2 <= m10 <= 4 and not 12 <= m100 <= 14:
        return few
    return many


def n_files(n):
    """«1 файл», «3 файла», «5 файлов» / «1 file», «3 files»."""
    word = _ru_plural(n, "файл", "файла", "файлов") if LANG == "ru" else ("file" if n == 1 else "files")
    return f"{n} {word}"


def n_sheets(n):
    """«1 лист», «3 листа», «5 листов» / «1 sheet», «3 sheets»."""
    word = _ru_plural(n, "лист", "листа", "листов") if LANG == "ru" else ("sheet" if n == 1 else "sheets")
    return f"{n} {word}"
