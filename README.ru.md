# Bybit Funding Rate — MCP-сервер

[![MCP](https://img.shields.io/badge/MCP-compatible-4B32C3)](https://modelcontextprotocol.io)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![ci](https://github.com/tordagaz-ops/bybit-funding-rate/actions/workflows/ci.yml/badge.svg)](https://github.com/tordagaz-ops/bybit-funding-rate/actions/workflows/ci.yml)

MCP-сервер, который даёт любому AI-агенту **ставки финансирования (funding rate)
бессрочных фьючерсов Bybit**: текущую ставку по символу, годовую доходность,
которую она подразумевает, поиск самых перегруженных позиций по всему рынку и
сравнение списка символов.

Только публичный API. Без ключей, без аккаунта, без регистрации.

> **Зачем это нужно.** Funding rate — это стоимость удержания позиции в
> перпетуале и самый чистый публичный индикатор перегруженности. Ставка `0.0001`
> за 8 часов — это `10.95%` годовых, и именно это число трейдеры и сравнивают.
> У языковой модели этих данных нет в обучающем наборе, и она не может надёжно
> посчитать их «из головы» — правильный ответ даёт только вызов инструмента.

---

## Инструменты

| Инструмент | Что делает | Аргументы |
|---|---|---|
| `get_funding_rate` | Текущая ставка финансирования по одному перпетуалу Bybit: сырая ставка, % за интервал, % годовых, время следующего расчёта (UTC), секунды до него, mark/last цена, открытый интерес | `symbol` (по умолчанию `BTCUSDT`) |
| `get_top_funding_rates` | Сканирует **все** перпетуалы Bybit и возвращает символы с наибольшей абсолютной ставкой | `limit` 1–50 (по умолчанию `10`), `min_abs_annualized_pct` (необязательный фильтр) |
| `compare_funding_rates` | Сортирует до 10 символов по годовой ставке; неизвестные символы возвращает списком, не ломая запрос | `symbols_csv` (по умолчанию `BTCUSDT,ETHUSDT,SOLUSDT`) |

Все три инструмента только читают данные (`readOnlyHint: true`) и принимают
любой формат символа: `BTCUSDT`, `btc/usdt`, `BTC-USDT`.

### Пример

```jsonc
// get_funding_rate {"symbol": "BTCUSDT"}
{
  "symbol": "BTCUSDT",
  "funding_rate": 0.0001,
  "funding_rate_pct": 0.01,
  "annualized_pct": 10.95,
  "funding_interval_hours": 8.0,
  "next_funding_time_utc": "2026-11-26T08:00:00Z",
  "seconds_to_funding": 3648,
  "mark_price": 60550.44,
  "last_price": 60548.4,
  "open_interest_usd": 4293114417.99,
  "turnover_24h_usd": 7404907076.89,
  "warning": null,
  "source": "bybit"
}
```

```jsonc
// get_top_funding_rates {"limit": 3}
{
  "as_of": "2026-11-26T06:59:11Z",
  "universe": 913,
  "returned": 3,
  "filter": {"min_abs_annualized_pct": null},
  "rates": [
    {"symbol": "MOVEUSDT", "funding_rate": -0.02,       "funding_rate_pct": -2.0,       "annualized_pct": -17520.0, "funding_interval_hours": 1.0, "warning": "extreme_rate"},
    {"symbol": "CTCUSDT",  "funding_rate": -0.02,       "funding_rate_pct": -2.0,       "annualized_pct": -4380.0,  "funding_interval_hours": 4.0, "warning": "extreme_rate"},
    {"symbol": "BABYUSDT", "funding_rate": -0.01057819, "funding_rate_pct": -1.057819,  "annualized_pct": -2316.624, "funding_interval_hours": 4.0, "warning": "extreme_rate"}
  ],
  "source": "bybit"
}
```

У записей, где годовая ставка превышает 1000%, появляется `warning: "extreme_rate"`
и локализованное поле `warning_message`: такие ставки стоят на пределе биржи или
относятся к символам с ежечасным расчётом, поэтому годовая цифра — сигнал стресса,
а не доходность, которую можно удерживать.

Ошибки не обрывают диалог, а приходят структурированными данными:

```jsonc
// get_funding_rate {"symbol": "BTCUSDTT"}
{
  "error": "symbol_not_found",
  "message": "Символ 'BTCUSDTT' не является перпетуалом Bybit. Проверьте написание тикера. Возможно, вы имели в виду: BTCUSDT?",
  "symbol": "BTCUSDTT",
  "suggestions": ["BTCUSDT"]
}
```

Коды ошибок: `empty_symbol`, `invalid_symbol`, `symbol_not_found`,
`no_symbols`, `too_many_symbols`, `no_data`, `timeout`, `network_error`,
`upstream_unavailable`, `upstream_rejected`, `bad_payload`.

---

## Установка

### Где он опубликован

- [Glama](https://glama.ai/mcp/servers/tordagaz-ops/bybit-funding-rate) — проиндексирован, есть своя страница.
- Smithery и MCPize — пока не опубликован. Строка `npx @smithery/cli` появится здесь, как
  только это случится; до тех пор пользуйтесь командами ниже.

### `uvx` (одна команда, без клонирования)

```bash
uvx --from git+https://github.com/tordagaz-ops/bybit-funding-rate mcp-bybit-funding-rate
```

### pip

```bash
pip install git+https://github.com/tordagaz-ops/bybit-funding-rate
bybit-funding-rate
```

### Docker

```bash
docker build -t bybit-funding-rate .
docker run -i --rm bybit-funding-rate                              # stdio
docker run -p 8000:8000 -e MCP_TRANSPORT=http bybit-funding-rate   # HTTP
```

---

## Подключение клиента

**Claude Desktop** — `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "bybit-funding-rate": {
      "command": "bybit-funding-rate",
      "env": { "MCP_LOCALE": "ru" }
    }
  }
}
```

**Claude Code**:

```bash
claude mcp add bybit-funding-rate -- bybit-funding-rate
```

**Любой stdio-клиент** — команда `python`, аргументы `["-m", "mcp_bybit_funding"]`
(после установки пакета).

**Streamable HTTP**:

```bash
MCP_TRANSPORT=http MCP_PORT=8000 bybit-funding-rate
# эндпоинт: http://localhost:8000/mcp
```

---

## Настройки

| Переменная | По умолчанию | Описание |
|---|---|---|
| `MCP_LOCALE` | `en` | Язык названий, описаний инструментов и сообщений: `en`, `es`, `ru` |
| `MCP_TRANSPORT` | `stdio` | `stdio` или `http` (streamable HTTP) |
| `MCP_HOST` | `0.0.0.0` | Адрес прослушивания, только для HTTP |
| `MCP_PORT` | `8000` | Порт, только для HTTP |
| `MCP_HTTP_USER_AGENT` | `mcp-tools/1.0` | Переопределить исходящий User-Agent |

Больше настроек нет. API-ключ не нужен, а кэш в памяти (30 с для сканирования
рынка, 5 с для отдельных символов) удерживает нагрузку в пределах публичных
лимитов Bybit.

---

## Что спросить у агента

- «Какая ставка финансирования по BTCUSDT и когда следующий расчёт?»
- «Где сейчас самые экстремальные ставки на Bybit?»
- «Сравни funding по BTC, ETH, SOL и TON — что дороже всего держать в лонге?»

---

## Разработка

```bash
python -m venv .venv
.venv\Scripts\activate           # Windows;  на macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
pytest                            # unit + live + end-to-end
pytest -m "not live"              # только офлайн
```

Тесты трёхуровневые:

1. **unit** — чистая логика и ретраи HTTP на замоканном транспорте, без сети;
2. **live** — реальный эндпоинт Bybit должен ответить и вернуть ожидаемую структуру;
3. **e2e** — запускает `python -m mcp_bybit_funding`, выполняет handshake по stdio,
   запрашивает список инструментов и вызывает их, включая испанскую и русскую локали.

Именно третий уровень доказывает, что пакет работает, когда его запускает
Smithery или MCPize.

---

## Источник данных и ограничения

- Источник: публичный REST Bybit v5, `/v5/market/tickers` (`category=linear`).
- `annualized_pct` — простая проекция текущей ставки на год
  (`ставка × число интервалов в году × 100`). Это не прогноз: ставка
  пересчитывается каждый интервал и возвращается к среднему.
- Интервал расчёта берётся из Bybit (`fundingIntervalHour`) с запасным
  значением 8 ч, потому что часть символов рассчитывается каждые 4 ч, а
  некоторые — ежечасно; именно поэтому ставки выше 1000% годовых помечаются
  `warning: extreme_rate`.
- Только линейные перпетуалы. Спот, обратные контракты и опционы не входят.
- Рыночные данные носят информационный характер и не являются инвестиционной рекомендацией.

## Бесплатно, донаты приветствуются

Сервер бесплатный: любой инструмент вызывается без оплаты, регистрации и
API-ключей. Если он экономит тебе время или деньги — можно отправить донат:
он идёт напрямую разработчику, без посредников.

| Сеть | Актив | Адрес |
| --- | --- | --- |
| Base | USDC / ETH | `0x832e9e0FC60c35A07cf80846A9eD27aa7cb4F637` |
| Ethereum | ETH | `0x832e9e0FC60c35A07cf80846A9eD27aa7cb4F637` |

В коде нет никакой привязки к донатам: ни телеметрии, ни проверки лицензии, ни
пробного периода. Весь исходный код под MIT.

## Что рядом

Тот же рынок, но шире: **[FundingScope](https://fundingscope.45.15.176.8.nip.io/tools)** — платный MCP-сервер для второй половины
картины: спреды фандинга между биржами с сортировкой по годовой доходности, базис перпетуала
к споту, открытый интерес, проскальзывание VWAP по реальному стакану под нужный объём,
проверка токенов и курсы ЦБ РФ — всё через одну точку с бесплатным пробным ключом. Этот
сервер остаётся бесплатным и самостоятельным, ключ ему не нужен; тот — для случая, когда
один вызов должен ответить на весь вопрос.

## Лицензия

MIT — см. [LICENSE](LICENSE).

---

**Другие языки:** [English](README.md) · [Español](README.es.md)
