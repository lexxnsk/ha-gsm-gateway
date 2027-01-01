> ☕ The modem runs on USB power, I run on coffee. If this saved you a trip to the SIM card drawer, [buy me a coffee](https://buymeacoffee.com/lexxnsk), or [via Revolut](https://revolut.me/lexxnsk).

# GSM Gateway for Home Assistant

**English** | [Русский](README.ru.md) | [Polski](README.pl.md)

Home Assistant integration for [gsm-telegram-gateway](https://github.com/lexxnsk/gsm-telegram-gateway): SMS, calls and
USSD through a USB modem. It talks to the gateway's REST API only, so it needs no webhooks and no YAML.

The integration's interface is in English, Russian and Polish.

## What you get

One device, **GSM Gateway**, with:

| Entity | What it shows |
|--------|---------------|
| Signal strength, Operator, Network type, Registration | live modem and network state (refreshed every 5 minutes and on every health change) |
| Gateway state, Modem state (Ready / Not ready), SIM ready, Roaming, SMS in storage | health of the gateway, the SIM and its message storage |
| SIM operator name, Packet data (on), SMS centre, Hardware version, Firmware, IMEI, ICCID, Serial number | diagnostics. They are on when the gateway reports the value; IMEI, ICCID and serial number need a token with the `admin` right and stay off without it |
| Gateway connection | on while Home Assistant holds its permanent connection to the gateway (network reachable, token accepted); incoming SMS and calls arrive over it |
| SIM balance, Check balance (optional) | set a balance USSD code (for example `*124*#`) in the integration's **Configure** dialog; pressing the button asks the operator; the sensor shows the first amount in the answer (for example `11.00 zl`), the whole text is in its `text` attribute. Off by default, a code can cost money |
| SMS sent today / this month / this year / in total, SMS left this month | counters of outgoing SMS in billed segments (a long text counts as several), kept by the gateway and updated after every send; the `messages` attribute has the number of messages. They need gateway 0.3 or later. The remaining count appears when you set `STATS__MONTHLY_LIMIT` on the gateway (see its README); without a limit that sensor stays off |
| Incoming SMS, Incoming call (event entities) | fire for every SMS or call; attributes `sender`, `text`, `received_at` / `number`, `rejected` |

The same events are also fired on the bus as `gsm_gateway_incoming_sms`, `gsm_gateway_incoming_call`,
`gsm_gateway_delivery_report`, `gsm_gateway_send_status` and `gsm_gateway_health_changed` (data: the gateway's event plus
`event_id`). Events are not lost while Home Assistant restarts: the position in the gateway's journal is stored.

### SMS as a notification channel

On the integration's page press **Add SMS recipient** (name and phone number in international form). Each recipient
becomes a notify entity named **SMS: <name>** (for example `notify.sms_me`), next to your phone apps in every
"notify" picker:

```yaml
action: notify.send_message
target:
  entity_id: notify.sms_me
data:
  title: House        # optional, put in front of the text
  message: Alarm in the hall
```

The modem sends one SMS at a time, and every SMS costs what your tariff says. For arbitrary numbers use the
`gsm_gateway.send_sms` service below.

### Services

| Service | Fields | Answer |
|---------|--------|--------|
| `gsm_gateway.send_sms` | `recipient`, `message` | `status` (`sent` / `failed`), `error`, `id` |
| `gsm_gateway.send_ussd` | `code` | `text`, `status`, `session_open` |
| `gsm_gateway.ussd_reply` | `text` | as above, for menus that wait for an answer |
| `gsm_gateway.ussd_cancel` | | closes the USSD session |

Numbers are passed as text, so `+48…` arrives intact. A USSD code can cost money.

## Install

1. HACS → three dots → **Custom repositories** → add `https://github.com/lexxnsk/ha-gsm-gateway`, type **Integration**.
2. Download **GSM Gateway**, restart Home Assistant.
3. **Settings → Devices & services → Add integration → GSM Gateway**: enter the gateway address
   (for example `http://192.168.1.10:8000`) and a token.

On the gateway, publish the REST API on an address Home Assistant can reach (`API_PUBLISH` in `.env`) and create a token
with the rights `status`, `read`, `send` and `ussd`:

```env
API__TOKENS=[{"name":"home-assistant","token":"<openssl rand -hex 32>","scopes":["status","read","send","ussd"]}]
```

## Example

```yaml
automation:
  - alias: Forward SMS to the phone
    triggers:
      - trigger: event
        event_type: gsm_gateway_incoming_sms
    actions:
      - action: notify.mobile_app_phone
        data:
          title: "SMS from {{ trigger.event.data.message.sender }}"
          message: "{{ trigger.event.data.message.text }}"
```

```yaml
script:
  sim_balance:
    sequence:
      - action: gsm_gateway.send_ussd
        data: { code: "*100#" }
        response_variable: answer
      - action: persistent_notification.create
        data: { title: SIM balance, message: "{{ answer.text }}" }
```
