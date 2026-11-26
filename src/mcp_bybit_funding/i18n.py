"""Localization: English (default), Spanish, Russian.

The active language is resolved at start-up from, in order:
``MCP_LOCALE``, ``LANGUAGE``, ``LANG``. Anything unsupported falls back to
English, so the server never fails because of a locale.
"""

from __future__ import annotations

import os
import re
from typing import Iterable

__all__ = ["DEFAULT_LOCALE", "SUPPORTED_LOCALES", "Locale", "detect_locale"]

DEFAULT_LOCALE = "en"
SUPPORTED_LOCALES = ("en", "es", "ru")

MESSAGES: dict[str, dict[str, str]] = {
    "en": {
        "server.instructions": (
            "Bybit perpetual futures funding rates. Use get_funding_rate for one "
            "symbol, get_top_funding_rates to scan the market for the most "
            "expensive funding, and compare_funding_rates to rank a shortlist. "
            "Public API, no key required. Rates are per funding interval (usually "
            "8h on Bybit); annualized_pct is the naive spot for that rate."
        ),
        "tool.get_funding_rate.title": "Get funding rate",
        "tool.get_funding_rate.description": (
            "Return the current Bybit perpetual funding rate for one symbol: raw "
            "rate, percentage per interval, annualised percentage, next funding "
            "time in UTC and seconds remaining. Works for USDT/USDC perpetuals. "
            "Example: symbol='BTC/USDT' or 'BTCUSDT'."
        ),
        "tool.get_top_funding_rates.title": "Top funding rates",
        "tool.get_top_funding_rates.description": (
            "Scan every Bybit perpetual and return the symbols with the largest "
            "absolute funding rate, sorted descending by magnitude. Useful to find "
            "crowded longs (positive rates) or crowded shorts (negative rates). "
            "Example: limit=10."
        ),
        "tool.compare_funding_rates.title": "Compare funding rates",
        "tool.compare_funding_rates.description": (
            "Compare funding rates for a comma-separated list of up to 10 symbols "
            "and rank them by annualised percentage. Reports symbols that are not "
            "listed on Bybit perpetuals instead of failing the whole request. "
            "Example: symbols_csv='BTCUSDT,ETHUSDT,SOLUSDT'."
        ),
        "param.symbol": "Trading symbol, e.g. BTCUSDT or BTC/USDT. Defaults to BTCUSDT.",
        "param.symbols_csv": "Comma-separated symbols, up to 10, e.g. BTCUSDT,ETHUSDT.",
        "param.limit": "How many symbols to return, between 1 and 50.",
        "param.min_abs_annualized_pct": (
            "Optional filter: keep only symbols whose absolute annualised rate is "
            "at least this percentage (e.g. 10 for 10%)."
        ),
        "err.timeout": "The upstream exchange did not answer in time. Try again.",
        "err.network_error": "Network error while contacting the exchange. Try again.",
        "err.upstream_unavailable": (
            "The exchange is temporarily unavailable or rate-limiting us. Try again shortly."
        ),
        "err.upstream_rejected": "The exchange rejected the request.",
        "err.bad_payload": "The exchange returned an unexpected response format.",
        "err.empty_symbol": "Symbol is empty. Pass a trading pair such as BTCUSDT.",
        "err.invalid_symbol": (
            "Invalid symbol '{symbol}'. Use letters, digits and / or - only, e.g. BTCUSDT."
        ),
        "err.symbol_not_found": (
            "Symbol '{symbol}' is not a Bybit perpetual. Check the ticker spelling."
        ),
        "err.no_symbols": "No symbols were provided. Pass at least one symbol.",
        "err.too_many_symbols": "Too many symbols: {count} given, the maximum is {max}.",
        "err.no_data": "No funding data available for this request.",
        "msg.did_you_mean": " Did you mean: {suggestions}?",
        "msg.extreme_rate": (
            "Extreme funding: annualised above 1000%. The rate is at the exchange "
            "cap or the symbol settles hourly, so treat the annualised figure as a "
            "stress signal, not a yield you can hold."
        ),
        "field.rate_basis": "rate",
    },
    "es": {
        "server.instructions": (
            "Tasas de financiación (funding) de los perpetuos de Bybit. Usa "
            "get_funding_rate para un símbolo, get_top_funding_rates para escanear "
            "el mercado en busca del funding más caro y compare_funding_rates para "
            "ordenar una lista corta. API pública, sin clave. Las tasas son por "
            "intervalo de funding (normalmente 8 h en Bybit); annualized_pct es la "
            "proyección anual simple de esa tasa."
        ),
        "tool.get_funding_rate.title": "Obtener tasa de funding",
        "tool.get_funding_rate.description": (
            "Devuelve la tasa de funding actual de un perpetuo de Bybit: tasa bruta, "
            "porcentaje por intervalo, porcentaje anualizado, próxima hora de funding "
            "en UTC y segundos restantes. Funciona con perpetuos USDT/USDC. "
            "Ejemplo: symbol='BTC/USDT' o 'BTCUSDT'."
        ),
        "tool.get_top_funding_rates.title": "Tasas de funding más altas",
        "tool.get_top_funding_rates.description": (
            "Escanea todos los perpetuos de Bybit y devuelve los símbolos con mayor "
            "valor absoluto de funding, ordenados de mayor a menor. Útil para detectar "
            "largos masificados (tasas positivas) o cortos masificados (negativas). "
            "Ejemplo: limit=10."
        ),
        "tool.compare_funding_rates.title": "Comparar tasas de funding",
        "tool.compare_funding_rates.description": (
            "Compara el funding de una lista de hasta 10 símbolos separados por comas "
            "y los ordena por porcentaje anualizado. Informa los símbolos que no "
            "cotizan en los perpetuos de Bybit en lugar de fallar toda la petición. "
            "Ejemplo: symbols_csv='BTCUSDT,ETHUSDT,SOLUSDT'."
        ),
        "param.symbol": "Símbolo de cotización, p. ej. BTCUSDT o BTC/USDT. Por defecto BTCUSDT.",
        "param.symbols_csv": "Símbolos separados por comas, hasta 10, p. ej. BTCUSDT,ETHUSDT.",
        "param.limit": "Cuántos símbolos devolver, entre 1 y 50.",
        "param.min_abs_annualized_pct": (
            "Filtro opcional: conserva solo los símbolos cuya tasa anualizada "
            "absoluta sea al menos este porcentaje (p. ej. 10 para 10 %)."
        ),
        "err.timeout": "El exchange no respondió a tiempo. Inténtalo de nuevo.",
        "err.network_error": "Error de red al contactar con el exchange. Inténtalo de nuevo.",
        "err.upstream_unavailable": (
            "El exchange no está disponible o nos está limitando. Inténtalo en unos segundos."
        ),
        "err.upstream_rejected": "El exchange rechazó la petición.",
        "err.bad_payload": "El exchange devolvió un formato de respuesta inesperado.",
        "err.empty_symbol": "El símbolo está vacío. Indica un par, por ejemplo BTCUSDT.",
        "err.invalid_symbol": (
            "Símbolo no válido '{symbol}'. Usa letras, dígitos y / o -, p. ej. BTCUSDT."
        ),
        "err.symbol_not_found": (
            "El símbolo '{symbol}' no es un perpetuo de Bybit. Revisa su escritura."
        ),
        "err.no_symbols": "No se indicó ningún símbolo. Indica al menos uno.",
        "err.too_many_symbols": "Demasiados símbolos: {count}, el máximo es {max}.",
        "err.no_data": "No hay datos de funding para esta petición.",
        "msg.did_you_mean": " ¿Quisiste decir: {suggestions}?",
        "msg.extreme_rate": (
            "Funding extremo: anualizado por encima del 1000 %. La tasa está en el "
            "límite del exchange o el símbolo liquida cada hora, así que trata la "
            "cifra anualizada como señal de estrés, no como una rentabilidad sostenible."
        ),
        "field.rate_basis": "tasa",
    },
    "ru": {
        "server.instructions": (
            "Ставки финансирования (funding rate) бессрочных фьючерсов Bybit. "
            "Используйте get_funding_rate для одного символа, get_top_funding_rates "
            "для поиска самых дорогих ставок по всему рынку и compare_funding_rates "
            "для сравнения списка символов. Публичный API, ключ не нужен. Ставка "
            "указана за интервал финансирования (обычно 8 ч на Bybit); "
            "annualized_pct — простая годовая проекция этой ставки."
        ),
        "tool.get_funding_rate.title": "Ставка финансирования",
        "tool.get_funding_rate.description": (
            "Возвращает текущую ставку финансирования бессрочного фьючерса Bybit: "
            "сырую ставку, процент за интервал, годовую доходность в процентах, "
            "время следующего расчёта в UTC и секунды до него. Работает для "
            "USDT/USDC-перпетуалов. Пример: symbol='BTC/USDT' или 'BTCUSDT'."
        ),
        "tool.get_top_funding_rates.title": "Самые высокие ставки",
        "tool.get_top_funding_rates.description": (
            "Сканирует все перпетуалы Bybit и возвращает символы с наибольшей "
            "абсолютной ставкой финансирования по убыванию. Помогает находить "
            "перегруженные лонги (положительные ставки) и перегруженные шорты "
            "(отрицательные). Пример: limit=10."
        ),
        "tool.compare_funding_rates.title": "Сравнить ставки",
        "tool.compare_funding_rates.description": (
            "Сравнивает ставки финансирования для списка до 10 символов через "
            "запятую и сортирует их по годовой доходности. Символы, которых нет "
            "в перпетуалах Bybit, возвращаются отдельным списком, а не ломают "
            "весь запрос. Пример: symbols_csv='BTCUSDT,ETHUSDT,SOLUSDT'."
        ),
        "param.symbol": "Торговый символ, например BTCUSDT или BTC/USDT. По умолчанию BTCUSDT.",
        "param.symbols_csv": "Символы через запятую, до 10, например BTCUSDT,ETHUSDT.",
        "param.limit": "Сколько символов вернуть, от 1 до 50.",
        "param.min_abs_annualized_pct": (
            "Необязательный фильтр: оставить только символы, у которых абсолютная "
            "годовая ставка не ниже этого процента (например, 10 для 10%)."
        ),
        "err.timeout": "Биржа не ответила вовремя. Попробуйте ещё раз.",
        "err.network_error": "Сетевая ошибка при обращении к бирже. Попробуйте ещё раз.",
        "err.upstream_unavailable": (
            "Биржа временно недоступна или ограничивает частоту запросов. "
            "Повторите попытку чуть позже."
        ),
        "err.upstream_rejected": "Биржа отклонила запрос.",
        "err.bad_payload": "Биржа вернула неожиданный формат ответа.",
        "err.empty_symbol": "Символ пуст. Укажите торговую пару, например BTCUSDT.",
        "err.invalid_symbol": (
            "Неверный символ '{symbol}'. Допустимы буквы, цифры и / или -, например BTCUSDT."
        ),
        "err.symbol_not_found": (
            "Символ '{symbol}' не является перпетуалом Bybit. Проверьте написание тикера."
        ),
        "err.no_symbols": "Не указано ни одного символа. Передайте хотя бы один.",
        "err.too_many_symbols": "Слишком много символов: {count}, максимум — {max}.",
        "err.no_data": "Нет данных по финансированию для этого запроса.",
        "msg.did_you_mean": " Возможно, вы имели в виду: {suggestions}?",
        "msg.extreme_rate": (
            "Экстремальная ставка: более 1000% годовых. Ставка находится на пределе "
            "биржи либо расчёт по символу ежечасный, поэтому относитесь к годовой "
            "цифре как к сигналу стресса, а не как к удерживаемой доходности."
        ),
        "field.rate_basis": "ставка",
    },
}

_LOCALE_RE = re.compile(r"^([a-z]{2,3})")


def detect_locale(candidates: Iterable[str | None] | None = None) -> str:
    """Resolve the requested locale, defaulting to English.

    Accepts values such as ``ru_RU.UTF-8``, ``es-419`` or ``EN`` and reduces
    them to a supported two-letter code.
    """
    if candidates is None:
        candidates = (
            os.getenv("MCP_LOCALE"),
            os.getenv("LANGUAGE"),
            os.getenv("LANG"),
        )
    for raw in candidates:
        if not raw:
            continue
        match = _LOCALE_RE.match(raw.strip().lower())
        if match and match.group(1) in SUPPORTED_LOCALES:
            return match.group(1)
    return DEFAULT_LOCALE


class Locale:
    """Lookup helper that never raises: falls back to English, then to the key."""

    def __init__(self, code: str | None = None) -> None:
        if code in SUPPORTED_LOCALES:
            self.code = code
        elif code:
            # An explicit, unsupported code falls back to detection (then English).
            self.code = detect_locale((code,))
        else:
            # No explicit choice: honour MCP_LOCALE / LANGUAGE / LANG.
            self.code = detect_locale()
        self._table = MESSAGES[self.code]
        self._fallback = MESSAGES[DEFAULT_LOCALE]

    def t(self, key: str, **kwargs: object) -> str:
        template = self._table.get(key) or self._fallback.get(key) or key
        if not kwargs:
            return template
        try:
            return template.format(**kwargs)
        except (KeyError, IndexError):
            return template

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"Locale({self.code!r})"
