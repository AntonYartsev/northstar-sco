# Holiday Rush Weather Mock

External weather feed for InterSystems Supply Chain Orchestrator (SCO) humidity integration. Writes one hourly weather CSV file per cycle into a drop folder monitored by `EnsLib.File.InboundAdapter` (using atomic temp-file + rename writes).

Uses Python 3 standard library only (no external packages).

- Warehouse: `LOC-WARE-001` (Harrisburg, PA — station `KMDT`)
- Demo "today": `2026-12-11`

## Data Credit

Recorded observations (ASOS `MDT`) and 3-hourly forecasts (NBS MOS `KMDT`) are sourced from the **Iowa Environmental Mesonet, Iowa State University** (public domain).

## How to Run

### Local CLI

```bash
cd humidity/weather-mock
python3 mock.py \
  --fixtures fixtures \
  --out /tmp/weather-out \
  --scenario recorded \
  --start 2026-12-05T00:00:00Z \
  --hours 24 \
  --speed 0
```

Options:
- `--scenario`: `recorded` (IEM data as recorded) or `storm` (deterministic 12 h high-humidity window starting 6 h after `--start`, raising dew point so RH is 90–98% in both observations and forecasts).
- `--speed`: `0` writes all files immediately; `S > 0` sleeps `3600 / S` seconds between hourly files.

### Docker

```bash
docker build -t hr-weather-mock humidity/weather-mock
docker run --rm \
  -v /tmp/weather-out:/out \
  -e SCENARIO=storm \
  -e START=2026-12-05T00:00:00Z \
  -e HOURS=24 \
  -e SPEED=0 \
  hr-weather-mock
```

### Refreshing Fixtures

The repository includes fixtures for `2026-12-01`..`2026-12-13` (complete UTC days, 367 observations, 52 forecast runs). They cover the demo "today" `2026-12-11` with 24 h of observations before it and 48 h of forecasts after it. To rebuild them:

```bash
cd humidity/weather-mock
python3 fetch_iem.py --start 2026-12-01 --end 2026-12-13 --out fixtures/
```

## CSV File Format

- Filename: `weather_<locationId>_<yyyymmddhh>.csv` (`hh` = cycle issue hour UTC).
- Header (exact column order):
  `locationId,validAt,kind,issuedAt,temperatureC,relativeHumidityPct,dewPointC,source,scenario`
- Each file represents one cycle: latest observation per hour for the previous 24 h (`kind=observation`) plus forecast rows for the next 48 h (`kind=forecast`).
- Timestamps: ISO 8601 UTC (`YYYY-MM-DDTHH:MM:SSZ`).
- Numbers: 1 decimal place, Celsius for temperatures and dew point, `%` for relative humidity (computed via the Magnus formula when missing).
- `source`: `iem-kmdt` for recorded rows, `scenario-storm` for rows modified by the storm window.
- `scenario`: `recorded` or `storm`.
