> ☕ Модем питается от USB, а я от кофе. Если проект избавил вас от возни с SIM-картами, [угостите меня кофе](https://buymeacoffee.com/lexxnsk), или [через Revolut](https://revolut.me/lexxnsk).

# GSM Gateway для Home Assistant

[English](README.md) | **Русский** | [Polski](README.pl.md)

Интеграция Home Assistant для [gsm-telegram-gateway](https://github.com/lexxnsk/gsm-telegram-gateway): SMS, звонки и
USSD через USB-модем. Она работает только с REST API шлюза, поэтому не нужны ни webhooks, ни YAML.

Интерфейс интеграции переведён на английский, русский и польский.

## Что вы получаете

Одно устройство, **GSM Gateway**, с такими сущностями:

| Сущность | Что показывает |
|----------|----------------|
| Signal strength, Operator, Network type, Registration | состояние модема и сети (обновляется раз в 5 минут и при каждом изменении состояния) |
| Gateway state, Modem state (Ready / Not ready), SIM ready, Roaming, SMS in storage | состояние шлюза, SIM-карты и хранилища сообщений |
| SIM operator name, Packet data (on), SMS centre, Hardware version, Firmware, IMEI, ICCID, Serial number | диагностика. Включаются, когда шлюз отдаёт значение; IMEI, ICCID и серийному номеру нужен токен с правом `admin`, без него они остаются выключенными |
| Gateway connection | включено, пока Home Assistant держит постоянное соединение со шлюзом (сеть доступна, токен принят); по нему приходят входящие SMS и звонки |
| SIM balance, Check balance (по желанию) | задайте USSD-код баланса (например `*124*#`) в окне **Настроить** интеграции; кнопка спрашивает оператора; сенсор показывает первую сумму из ответа (например `11.00 zl`), весь текст лежит в его атрибуте `text`. По умолчанию выключено, код может стоить денег |
| SMS sent today / this month / this year / in total, SMS left this month | счётчики исходящих SMS в оплачиваемых частях (длинный текст считается как несколько), их ведёт шлюз, обновляются после каждой отправки; в атрибуте `messages` число сообщений. Нужен шлюз версии 0.3 или новее. Остаток появляется, когда на шлюзе задан `STATS__MONTHLY_LIMIT` (см. его README); без лимита этот сенсор остаётся выключенным |
| Incoming SMS, Incoming call (сущности-события) | срабатывают на каждое SMS и звонок; атрибуты `sender`, `text`, `received_at` / `number`, `rejected` |

Те же события отправляются в шину как `gsm_gateway_incoming_sms`, `gsm_gateway_incoming_call`,
`gsm_gateway_delivery_report`, `gsm_gateway_send_status` и `gsm_gateway_health_changed` (данные: событие шлюза плюс
`event_id`). События не теряются, пока Home Assistant перезапускается: позиция в журнале шлюза сохраняется.

### SMS как канал уведомлений

На странице интеграции нажмите **Add SMS recipient** (имя и номер телефона в международном виде). Каждый получатель
становится notify-сущностью с именем **SMS: имя** (например `notify.sms_me`), рядом с приложениями на вашем телефоне
в любом списке «notify»:

```yaml
action: notify.send_message
target:
  entity_id: notify.sms_me
data:
  title: Дом          # необязательно, ставится перед текстом
  message: Тревога в коридоре
```

Модем отправляет по одному SMS за раз, и каждое SMS стоит столько, сколько указано в вашем тарифе. Для произвольных
номеров используйте сервис `gsm_gateway.send_sms` ниже.

### Сервисы

| Сервис | Поля | Ответ |
|--------|------|-------|
| `gsm_gateway.send_sms` | `recipient`, `message` | `status` (`sent` / `failed`), `error`, `id` |
| `gsm_gateway.send_ussd` | `code` | `text`, `status`, `session_open` |
| `gsm_gateway.ussd_reply` | `text` | как выше, для меню, которые ждут ответа |
| `gsm_gateway.ussd_cancel` | | закрывает USSD-сессию |

Номера передаются текстом, поэтому `+48…` доходит без искажений. USSD-код может стоить денег.

## Установка

1. HACS → три точки → **Custom repositories** → добавьте `https://github.com/lexxnsk/ha-gsm-gateway`, тип **Integration**.
2. Скачайте **GSM Gateway**, перезапустите Home Assistant.
3. **Настройки → Устройства и службы → Добавить интеграцию → GSM Gateway**: введите адрес шлюза
   (например `http://192.168.1.10:8000`) и токен.

На шлюзе откройте REST API на адресе, доступном Home Assistant (`API_PUBLISH` в `.env`), и создайте токен
с правами `status`, `read`, `send` и `ussd`:

```env
API__TOKENS=[{"name":"home-assistant","token":"<openssl rand -hex 32>","scopes":["status","read","send","ussd"]}]
```

## Пример

```yaml
automation:
  - alias: Пересылать SMS на телефон
    triggers:
      - trigger: event
        event_type: gsm_gateway_incoming_sms
    actions:
      - action: notify.mobile_app_phone
        data:
          title: "SMS от {{ trigger.event.data.message.sender }}"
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
        data: { title: Баланс SIM, message: "{{ answer.text }}" }
```
