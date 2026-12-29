"""Constants of the GSM Gateway integration."""

from __future__ import annotations

DOMAIN = "gsm_gateway"

CONF_URL = "url"
CONF_TOKEN = "token"
CONF_BALANCE_CODE = "balance_code"
CONF_NAME = "name"
CONF_NUMBER = "number"
SUBENTRY_RECIPIENT = "recipient"

# Bus event fired for every gateway event: gsm_gateway_incoming_sms, gsm_gateway_incoming_call, ...
EVENT_PREFIX = f"{DOMAIN}_"

SIGNAL_EVENT = f"{DOMAIN}_event_{{}}"
SIGNAL_CONNECTED = f"{DOMAIN}_connected_{{}}"
SIGNAL_BALANCE = f"{DOMAIN}_balance_{{}}"

STORE_VERSION = 1

# The network may take up to the gateway's MODEM__USSD_TIMEOUT (60 s) to answer; sending an SMS can take about a minute.
SLOW_REQUEST_TIMEOUT = 75
