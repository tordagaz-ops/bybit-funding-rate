# Bybit Funding Rate — servidor MCP

[![MCP](https://img.shields.io/badge/MCP-compatible-4B32C3)](https://modelcontextprotocol.io)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![ci](https://github.com/tordagaz-ops/bybit-funding-rate/actions/workflows/ci.yml/badge.svg)](https://github.com/tordagaz-ops/bybit-funding-rate/actions/workflows/ci.yml)

Servidor MCP que entrega a cualquier agente de IA las **tasas de financiación
(funding) de los perpetuos de Bybit**: la tasa actual de un símbolo, la
rentabilidad anualizada que implica, un escaneo del mercado para encontrar las
posiciones más saturadas y la comparación de una lista de símbolos.

Solo API pública. Sin clave, sin cuenta, sin registro.

> **Por qué es útil.** El funding es el coste de mantener una posición en un
> perpetuo y el indicador público más limpio de posicionamiento. Una tasa de
> `0.0001` cada 8 horas equivale a `10,95 %` anualizado — el número que los
> traders realmente comparan. El modelo no tiene estos datos en su entrenamiento
> y no puede calcularlos de memoria con fiabilidad, así que la única respuesta
> correcta es una llamada a la herramienta.

---

## Herramientas

| Herramienta | Qué hace | Argumentos |
|---|---|---|
| `get_funding_rate` | Tasa de funding actual de un perpetuo de Bybit: tasa bruta, % por intervalo, % anualizado, próximo cobro en UTC, segundos restantes, precio mark/last e interés abierto | `symbol` (por defecto `BTCUSDT`) |
| `get_top_funding_rates` | Escanea **todos** los perpetuos de Bybit y devuelve los símbolos con mayor valor absoluto de funding | `limit` 1–50 (por defecto `10`), `min_abs_annualized_pct` (filtro opcional) |
| `compare_funding_rates` | Ordena hasta 10 símbolos por tasa anualizada; los símbolos desconocidos se devuelven en una lista aparte sin romper la petición | `symbols_csv` (por defecto `BTCUSDT,ETHUSDT,SOLUSDT`) |

Las tres son de solo lectura (`readOnlyHint: true`) y aceptan cualquier formato:
`BTCUSDT`, `btc/usdt`, `BTC-USDT`.

### Ejemplo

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

Las entradas cuya tasa anualizada supera el 1000 % incluyen `warning: "extreme_rate"`
y un `warning_message` localizado: esas tasas están en el límite del exchange o en
símbolos que liquidan cada hora, así que la cifra anualizada es una señal de estrés,
no una rentabilidad sostenible.

Los errores nunca cortan la conversación: llegan como datos estructurados.

```jsonc
// get_funding_rate {"symbol": "BTCUSDTT"}
{
  "error": "symbol_not_found",
  "message": "El símbolo 'BTCUSDTT' no es un perpetuo de Bybit. Revisa su escritura. ¿Quisiste decir: BTCUSDT?",
  "symbol": "BTCUSDTT",
  "suggestions": ["BTCUSDT"]
}
```

Códigos de error: `empty_symbol`, `invalid_symbol`, `symbol_not_found`,
`no_symbols`, `too_many_symbols`, `no_data`, `timeout`, `network_error`,
`upstream_unavailable`, `upstream_rejected`, `bad_payload`.

---

## Instalación

### Dónde está publicado

- [Glama](https://glama.ai/mcp/servers/tordagaz-ops/bybit-funding-rate) — indexado, con su propia página.
- Smithery y MCPize — todavía no está publicado. La línea `npx @smithery/cli` aparecerá aquí
  en cuanto lo esté; mientras tanto use los comandos de abajo.

### `uvx` (un comando, sin clonar)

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

## Conectar el cliente

**Claude Desktop** — `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "bybit-funding-rate": {
      "command": "bybit-funding-rate",
      "env": { "MCP_LOCALE": "es" }
    }
  }
}
```

**Claude Code**:

```bash
claude mcp add bybit-funding-rate -- bybit-funding-rate
```

**Cualquier cliente stdio** — comando `python`, argumentos
`["-m", "mcp_bybit_funding"]` tras instalar el paquete.

**Streamable HTTP**:

```bash
MCP_TRANSPORT=http MCP_PORT=8000 bybit-funding-rate
# endpoint: http://localhost:8000/mcp
```

---

## Configuración

| Variable | Por defecto | Descripción |
|---|---|---|
| `MCP_LOCALE` | `en` | Idioma de títulos, descripciones y mensajes: `en`, `es`, `ru` |
| `MCP_TRANSPORT` | `stdio` | `stdio` o `http` (streamable HTTP) |
| `MCP_HOST` | `0.0.0.0` | Dirección de escucha, solo HTTP |
| `MCP_PORT` | `8000` | Puerto, solo HTTP |
| `MCP_HTTP_USER_AGENT` | `mcp-tools/1.0` | Sustituye el User-Agent de salida |

No hay nada más que configurar. No hace falta clave de API y la caché en memoria
(30 s para el escaneo de mercado, 5 s para símbolos individuales) mantiene el uso
dentro de los límites públicos de Bybit.

---

## Qué preguntar al agente

- «¿Cuál es el funding de BTCUSDT y cuándo es el próximo cobro?»
- «¿Qué perpetuos de Bybit tienen ahora el funding más extremo?»
- «Compara el funding de BTC, ETH, SOL y TON: ¿cuál es el más caro de mantener en largo?»

---

## Desarrollo

```bash
python -m venv .venv
.venv/Scripts/activate           # Windows;  en macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
pytest                            # unit + live + end-to-end
pytest -m "not live"              # solo offline
```

La batería tiene tres niveles:

1. **unit** — lógica pura y reintentos HTTP con un transporte simulado, sin red;
2. **live** — el endpoint real de Bybit debe responder con la estructura documentada;
3. **e2e** — lanza `python -m mcp_bybit_funding`, hace el handshake MCP por stdio,
   lista las herramientas y las invoca, incluidas las variantes en español y ruso.

El tercer nivel es el que demuestra que el paquete funciona cuando lo lanzan
Smithery o MCPize.

---

## Fuente de datos y limitaciones

- Fuente: REST público Bybit v5, `/v5/market/tickers` (`category=linear`).
- `annualized_pct` es la proyección simple de la tasa actual a un año
  (`tasa × intervalos por año × 100`). No es una previsión: el funding se
  recalcula en cada intervalo y revierte a la media.
- El intervalo de liquidación se lee de Bybit (`fundingIntervalHour`) con 8 h como
  valor de reserva, porque algunos símbolos liquidan cada 4 h y unos pocos cada
  hora; por eso las tasas por encima del 1000 % anualizado se marcan con
  `warning: extreme_rate`.
- Solo perpetuos lineales. Spot, contratos inversos y opciones quedan fuera.
- Los datos de mercado son informativos y no constituyen asesoramiento financiero.

## Gratis, y se agradecen las donaciones

Este servidor es gratuito: todas las herramientas se pueden llamar sin pago, sin
registro y sin clave de API. Si te ahorra tiempo o dinero, puedes enviar una
donación -- llega directamente al desarrollador, sin plataforma de por medio.

| Red | Activo | Dirección |
| --- | --- | --- |
| Base | USDC / ETH | `0x832e9e0FC60c35A07cf80846A9eD27aa7cb4F637` |
| Ethereum | ETH | `0x832e9e0FC60c35A07cf80846A9eD27aa7cb4F637` |

Nada en el código depende de las donaciones: sin telemetría, sin comprobación de
licencia, sin demo que caduque. Todo el código está bajo licencia MIT.

## Relacionado

El mismo mercado, con más alcance: **[FundingScope](https://fundingscope.45.15.176.8.nip.io/tools)** es un servidor MCP alojado para
la otra mitad de la imagen — diferenciales de financiación entre exchanges ordenados por
rentabilidad anualizada, base del perpetuo frente al spot, interés abierto, deslizamiento VWAP
sobre el libro real para un nocional dado, seguridad de tokens y tasas del Banco de Rusia, todo
en un solo endpoint con clave de prueba gratuita. Este servidor sigue siendo gratuito,
autónomo y sin clave; aquel es para cuando una sola llamada debe responder la pregunta completa.

## Licencia

MIT — ver [LICENSE](LICENSE).

---

**Otros idiomas:** [English](README.md) · [Русский](README.ru.md)
