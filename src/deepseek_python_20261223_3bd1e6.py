# parser.py
"""Модуль получения и парсинга таблицы"""

import time

from config import CONFIG, ROW_SELECTORS


# -----------------------------------------------------------------
# Получение строк из текущего DOM
# -----------------------------------------------------------------
def get_table_rows(page, verbose=True):
    """Получение всех строк таблицы с несколькими стратегиями."""
    if verbose:
        print("📊 Получение строк таблицы...")

    rows = []
    for selector in ROW_SELECTORS:
        try:
            temp_rows = page.locator(selector).all()
            if temp_rows:
                rows = temp_rows
                if verbose:
                    print(f"   ✅ Найдено {len(rows)} строк по селектору: {selector}")
                break
        except Exception:
            continue

    if not rows:
        if verbose:
            print("   ❌ Строки не найдены!")
        return []

    # Фильтрация: убираем заголовки и пустые строки
    valid_rows = []
    for row in rows:
        try:
            cells = row.locator("td").all()
            if len(cells) >= 3:
                first_cell_text = cells[0].inner_text().strip() if cells else ''
                if first_cell_text and not first_cell_text.lower().startswith(
                    ('инструмент', 'символ', 'название')
                ):
                    valid_rows.append(row)
        except Exception:
            continue

    if valid_rows:
        rows = valid_rows
        if verbose:
            print(f"   ✅ После фильтрации: {len(rows)} строк")

    return rows


# -----------------------------------------------------------------
# Извлечение текста из ячеек
# -----------------------------------------------------------------
def parse_cell_text(cell):
    """Извлечение текста из ячейки с очисткой."""
    try:
        text = cell.inner_text().strip()
        return ' '.join(text.split())
    except Exception:
        return ''


def get_cells_from_row(row):
    """Получение всех ячеек из строки."""
    cells = row.locator("td").all()
    return [parse_cell_text(cell) for cell in cells]


def extract_instrument(cell_texts):
    """Извлечение названия инструмента из ячейки."""
    if not cell_texts:
        return ''
    parts = cell_texts[0].split()
    if len(parts) >= 2:
        return parts[0]
    return cell_texts[0]


def parse_coin_data(cell_texts):
    """Парсинг одной монеты из ячеек таблицы."""
    instrument = extract_instrument(cell_texts)

    def get(i):
        return cell_texts[i] if len(cell_texts) > i else ''

    return {
        'Инструмент': instrument,
        'Рейтинг': get(1),
        'Цена': get(2),
        'Изм. %24ч': get(3),
        'Рын. кап.': get(4),
        'Объём USD 24ч': get(5),
        'Циркул. предложение': get(6),
        'Объём / Рын. капитализ.': get(7),
        'Доминация в соцсетях %': get(8),
        'Категория': get(9),
        'Тех. рейтинг': get(10),
    }


def _rating_to_int(value):
    """'1' → 1, '—' → большое число. Ключ для сортировки."""
    try:
        return int(str(value).strip())
    except (ValueError, TypeError):
        return 999999


# -----------------------------------------------------------------
# Главный цикл сбора: прокрутка + накопление
# -----------------------------------------------------------------
def collect_crypto_data(page, max_coins=CONFIG['max_coins']):
    """
    Полный цикл: многократная прокрутка + накопление данных.

    Устойчиво к «виртуализированной» таблице TradingView: если строки
    исчезают из DOM при прокрутке, монеты всё равно накапливаются в
    словаре по тикеру и не теряются.
    """
    print(f"🎯 Сбор данных: цель {max_coins} монет")
    collected = {}  # instrument -> data dict

    def harvest_once():
        """Прочитать видимые строки и добавить новые в collected."""
        try:
            rows = get_table_rows(page, verbose=False)
        except Exception as e:
            print(f"   ⚠️ Ошибка чтения строк: {e}")
            return 0

        added = 0
        for row in rows:
            try:
                cells = get_cells_from_row(row)
                if len(cells) < 3:
                    continue
                data = parse_coin_data(cells)
                name = data['Инструмент']
                if not name or name in collected:
                    continue
                collected[name] = data
                added += 1
            except Exception:
                continue
        return added

    # 1. Первый сбор — что видно без прокрутки
    harvest_once()
    print(f"   📥 Старт: {len(collected)} монет в DOM")

    # 2. Цикл: скролл → сбор → дедупликация
    max_rounds = 40
    stall_rounds = 0

    for round_no in range(1, max_rounds + 1):
        if len(collected) >= max_coins:
            print(f"✅ Достигнуто {len(collected)} монет (цель {max_coins})")
            break

        # Мульти-скролл: колесо + JS + End
        try:
            page.mouse.wheel(0, 3000)
        except Exception:
            pass
        try:
            page.evaluate("window.scrollBy(0, 3000)")
        except Exception:
            pass
        try:
            page.keyboard.press("End")
        except Exception:
            pass

        time.sleep(3)
        added = harvest_once()
        print(f"   Раунд {round_no}: +{added} → {len(collected)} монет")

        if added == 0:
            stall_rounds += 1
            if stall_rounds >= 5:
                print(f"⚠️ 5 раундов без прироста (остановились на {len(collected)})")
                break
        else:
            stall_rounds = 0

    # 3. Сортировка по рейтингу и обрезка до max_coins
    result = sorted(
        collected.values(),
        key=lambda d: _rating_to_int(d.get('Рейтинг', '')),
    )[:max_coins]

    print(f"✅ Итого собрано: {len(result)} уникальных монет (цель {max_coins})")
    if len(result) < max_coins:
        print(
            f"⚠️ Не хватает {max_coins - len(result)} монет — "
            f"TradingView не отдал больше строк"
        )

    return result