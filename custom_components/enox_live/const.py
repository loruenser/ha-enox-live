"""Constants for the enox.live integration."""

from datetime import timedelta

DOMAIN = "enox_live"
CONF_API_KEY = "api_key"
API_URL = "https://enox-energy-api.shared.salzburg-ag.tech/api/readings"
UPDATE_INTERVAL = timedelta(seconds=30)
PLATFORMS = ["sensor"]
