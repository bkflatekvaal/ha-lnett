# Lnett Tariff for Home Assistant

Display Lnett's published grid tariffs in Home Assistant, with automatic switching
between day and night/weekend prices. No Lnett account or API key is required.

## Installation

Requires Home Assistant 2025.1.0 or newer and internet access to fetch tariff data.

### Marketplace (recommended)

The Marketplace is built into Home Assistant 2026.11 and newer.

1. Open **Settings > Marketplace** as an administrator. Accept the community
   content notice if this is your first visit.
2. Select **Add from link**, enter
   `https://github.com/bkflatekvaal/ha-lnett`, and select **Add**.
   Connect your GitHub account when prompted. If asked for a type, choose
   **Integration**.
3. Open **Lnett Tariff**, select **Install**, review the version, and confirm.
4. Complete the integration setup when it opens. Restart Home Assistant if
   prompted. If setup does not open, go to **Settings > Devices & services >
   Add integration** and select **Lnett Tariff**.

Updates appear under **Settings > Updates**. Restart Home Assistant after updating
an installed integration.

See the [Marketplace documentation](https://www.home-assistant.io/integrations/marketplace/)
for help with GitHub connection or installation.

### Manual installation

1. Download and extract the source-code ZIP from the
   [latest release](https://github.com/bkflatekvaal/ha-lnett/releases/latest).
2. Copy the `custom_components/lnett` folder into your Home Assistant configuration
   directory, so it contains `custom_components/lnett/manifest.json`.
3. Restart Home Assistant and add **Lnett Tariff** under
   **Settings > Devices & services > Add integration**.

## Available sensors

Entity names follow your Home Assistant language. The English names are listed below.

| Sensor | What it shows | Unit |
| --- | --- | --- |
| Energy tariff | Current day or night/weekend energy tariff | øre/kWh |
| Energy tariff day | Published day tariff | øre/kWh |
| Energy tariff night/weekend | Published night/weekend tariff | øre/kWh |
| Electricity consumption tax | Published consumption tax | øre/kWh |
| Enova fee | Published Enova fee | øre/kWh |
| Total | Current energy tariff + consumption tax + Enova fee | øre/kWh |
| Capacity tariff | One sensor per published capacity tier | NOK/month |
| Day tariff | On during day tariff; off during night/weekend tariff | On/off |

**Total** is the variable grid cost per kWh. Electricity supplier charges and the
monthly capacity tariff are excluded. The integration shows all published capacity
tiers; it does not calculate which tier applies to your consumption.

**Energy tariff** includes day and night prices as attributes. **Total** includes
day and night totals. Use **Day tariff** as a trigger for automations.

## Tariff times and updates

- Day tariff: Monday–Friday, 06:00–22:00, excluding Norwegian public holidays.
- Night/weekend tariff: all other times, including weekends and public holidays.

Set your Home Assistant time zone to **Europe/Oslo** so switching follows Norwegian
time. Day/night sensor values are refreshed every minute.

Published prices are fetched at setup and at midnight in Europe/Oslo, including
when daylight saving time changes. Each successful fetch selects the latest price
list effective on that date. Future price lists are ignored until their effective
date. Failed updates are retried after 15 minutes, or at the next midnight if that
comes sooner. A price change requires a successful fetch.

## Troubleshooting

If setup fails or sensors become unavailable, check that Home Assistant can reach
[Lnett's price page](https://www.l-nett.no/nettleie/priser-og-vilkar-privat/) and
look for **Lnett** errors in the Home Assistant logs. A failed fetch or incomplete
price list marks the update as failed and keeps the last successfully fetched data.

Report problems in [GitHub Issues](https://github.com/bkflatekvaal/ha-lnett/issues).
Include your integration version and relevant logs.

## Version history

See [CHANGELOG.md](CHANGELOG.md) for changes in each version.

## Development

Use Python 3.13 or 3.14 in a virtual environment on Linux. Install the test
dependencies and run the suite:

```sh
python -m pip install -r requirements-test.txt
python -m pytest -q
```

The tests use Home Assistant's coordinator with simulated HTTP responses and
timer callbacks. They cover Oslo midnight, daylight saving time, year-end price
selection, failed updates, recovery, and unloading. GitHub Actions runs the suite
against Home Assistant 2025.1 on Python 3.13 and 2026.12 on Python 3.14.
