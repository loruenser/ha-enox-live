# enox.live for Home Assistant

[![Home Assistant Marketplace](https://img.shields.io/badge/Home%20Assistant-Marketplace-blue?logo=homeassistant&logoColor=white)](https://www.home-assistant.io/integrations/marketplace)
[![Latest release](https://img.shields.io/github/v/release/loruenser/ha-enox-live?display_name=tag)](https://github.com/loruenser/ha-enox-live/releases)
[![Downloads](https://img.shields.io/github/downloads/loruenser/ha-enox-live/total)](https://github.com/loruenser/ha-enox-live/releases)
[![License](https://img.shields.io/github/license/loruenser/ha-enox-live)](LICENSE)
[![Translations](https://img.shields.io/badge/translations-DE%20%7C%20EN-yellow)](custom_components/enox_live/translations/)

[![Buy Me a Coffee](https://www.buymeacoffee.com/assets/img/custom_images/orange_img.png)](https://buymeacoffee.com/loruenser)

Home Assistant custom integration for the [enox.live Readings API](https://enox-devportal-prod-avg7bgbth7gkfphg.a03.azurefd.net/de/articles/overview.html). It brings readings from enox.live smart meter sticks into Home Assistant, including sensors that can be used by the Energy dashboard.

> This is an independent community integration. It is not affiliated with or endorsed by Salzburg AG or enox.energy.

## Features

- Imports and exports power and cumulative energy readings.
- Adds voltage and current sensors for each available phase.
- Creates entities for every enox.live device accessible to the API key.
- Supports both the documented OBIS and human-readable API response formats.
- Uses the documented readings API and a scoped API key; it does not log in to or scrape the enox app.
- Supports API-key reauthentication and configurable polling (15–300 seconds; default 30 seconds).
- Energy totals are converted from Wh to kWh and use `total_increasing`, ready for the Home Assistant Energy dashboard.

## Requirements

- Home Assistant 2024.6.0 or newer.
- An enox.live stick set up and visible in the enox app to receive sensors. You can complete the initial Home Assistant setup without a stick, but no meter entities appear until readings are available.
- An enox API key with permission to read meter readings.
- Internet access from Home Assistant to `enox-energy-api.shared.salzburg-ag.tech`.

The API is a cloud service. The stick sends readings to enox and Home Assistant polls the API; this integration does not connect directly to the meter over the local network.

## Security

The API key is stored in Home Assistant's config entry and sent only to the fixed enox API endpoint over HTTPS with certificate validation. Redirects are rejected so the key is not forwarded to a different host. API responses are size-limited and their numeric values are checked before creating sensors. Keep Home Assistant configuration backups private, and never post API keys or raw account data in public issues.

## Installation with Home Assistant 2026.11 or newer

1. Open **Settings → Marketplace**.
2. Select **Add from link** in the upper-right corner.
3. Enter `https://github.com/loruenser/ha-enox-live`. Connect GitHub if Home Assistant asks, then select **Add**.
4. Open the repository page, select **Install**, review the version, and confirm.
5. Home Assistant opens the enox.live setup flow. If you close it, go to **Settings → Devices & services → Add integration** and select **enox.live**.
6. Enter an API key with reading access.

## Installation with HACS on Home Assistant 2026.10 or older

1. In HACS, open **Integrations** and choose the menu in the upper-right corner.
2. Select **Custom repositories**.
3. Add `https://github.com/loruenser/ha-enox-live` and choose **Integration** as the category.
4. Find **enox.live**, install it, and restart Home Assistant.
5. Go to **Settings → Devices & services → Add integration** and search for **enox.live**.
6. Enter an API key with reading access.

## Create an API key

Create an API key in the [enox API key manager](https://enox-user-management-ui.shared.salzburg-ag.tech/api-keys). Grant only the reading access needed by Home Assistant. The API key is a credential: keep it private, do not paste it into public issue reports, and revoke it in the enox portal if it is exposed.

The API documentation describes the `x-api-key` header and `GET /api/readings`. The integration requests the OBIS representation and uses the latest reading by default. See the [API usage guide](https://enox-devportal-prod-avg7bgbth7gkfphg.a03.azurefd.net/de/articles/usage.html) and [authentication guide](https://enox-devportal-prod-avg7bgbth7gkfphg.a03.azurefd.net/de/articles/authentication.html).

## Home Assistant Energy dashboard

After setup, each meter device has these energy entities:

- **Energy imported** (`sensor.*_energy_imported`) — cumulative electricity drawn from the grid.
- **Energy exported** (`sensor.*_energy_exported`) — cumulative electricity fed into the grid.

In **Settings → Dashboards → Energy**, select the imported sensor as grid consumption. If you have solar generation or otherwise export energy, select the exported sensor as return to grid. The sensors are in kWh with `device_class: energy` and `state_class: total_increasing`.

Power sensors report current import and export in W. Per-phase voltage and current sensors and diagnostic firmware/Wi-Fi sensors are also provided when the API returns those fields.

## Polling and data freshness

The default polling interval is 30 seconds. Change it in the integration's **Configure** options, from 15 to 300 seconds. The API documents a limit of 20 requests per user per minute. Polling every 15 seconds makes four requests a minute per configured entry, well below that limit. The actual freshness depends on when the stick uploads its latest meter reading.

Home Assistant will retain its long-term statistics for the Energy dashboard. enox historical records are not imported as a historical backfill.

## Troubleshooting

- **Invalid key / forbidden:** Confirm that the key is active and includes reading permission. Use reauthentication after rotating a key.
- **No devices/readings:** Confirm that the stick is set up in the enox app and that the API key can access that device.
- **Unavailable entities:** Check Home Assistant's connectivity and the integration logs. The device's Wi-Fi strength sensor can help diagnose a weak connection at the meter.
- **Energy sensor missing from the Energy dashboard:** Ensure the meter has produced at least one reading and that the entity has a numeric value.

## Contributing

Bug reports and pull requests are welcome. Please do not include API keys, meter identifiers, account details, or raw personal meter data in public issues. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

MIT. See [LICENSE](LICENSE).
