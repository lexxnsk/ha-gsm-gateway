> ☕ Modem zasilany jest z USB, a ja z kawy. Jeśli ten projekt oszczędził Ci grzebania w kartach SIM, [postaw mi kawę](https://buymeacoffee.com/lexxnsk), albo [przez Revolut](https://revolut.me/lexxnsk).

# GSM Gateway dla Home Assistant

[English](README.md) | [Русский](README.ru.md) | **Polski**

Integracja Home Assistant dla [gsm-telegram-gateway](https://github.com/lexxnsk/gsm-telegram-gateway): SMS-y, połączenia
i USSD przez modem USB. Korzysta wyłącznie z REST API bramki, więc nie potrzebuje ani webhooków, ani YAML.

Interfejs integracji jest przetłumaczony na angielski, rosyjski i polski.

## Co dostajesz

Jedno urządzenie, **GSM Gateway**, z takimi encjami:

| Encja | Co pokazuje |
|-------|-------------|
| Signal strength, Operator, Network type, Registration | stan modemu i sieci (odświeżany co 5 minut i przy każdej zmianie stanu) |
| Gateway state, Modem state (Ready / Not ready), SIM ready, Roaming, SMS in storage | stan bramki, karty SIM i jej pamięci wiadomości |
| SIM operator name, Packet data (on), SMS centre, Hardware version, Firmware, IMEI, ICCID, Serial number | diagnostyka. Są włączone, gdy bramka podaje wartość; IMEI, ICCID i numer seryjny wymagają tokenu z uprawnieniem `admin`, bez niego pozostają wyłączone |
| Gateway connection | włączone, dopóki Home Assistant utrzymuje stałe połączenie z bramką (sieć osiągalna, token przyjęty); tędy przychodzą SMS-y i połączenia przychodzące |
| SIM balance, Check balance (opcjonalnie) | ustaw kod USSD salda (na przykład `*124*#`) w oknie **Konfiguruj** integracji; przycisk pyta operatora; czujnik pokazuje pierwszą kwotę z odpowiedzi (na przykład `11.00 zl`), cały tekst jest w jego atrybucie `text`. Domyślnie wyłączone, kod może kosztować |
| SMS sent today / this month / this year / in total, SMS left this month | liczniki wysłanych SMS-ów w płatnych częściach (długi tekst liczy się jako kilka), prowadzi je bramka, aktualizowane po każdej wysyłce; atrybut `messages` zawiera liczbę wiadomości. Wymagają bramki w wersji 0.3 lub nowszej. Pozostała liczba pojawia się, gdy na bramce ustawisz `STATS__MONTHLY_LIMIT` (zob. jej README); bez limitu ten czujnik pozostaje wyłączony |
| Incoming SMS, Incoming call (encje zdarzeń) | uruchamiają się przy każdym SMS-ie i połączeniu; atrybuty `sender`, `text`, `received_at` / `number`, `rejected` |

Te same zdarzenia są wysyłane na szynę jako `gsm_gateway_incoming_sms`, `gsm_gateway_incoming_call`,
`gsm_gateway_delivery_report`, `gsm_gateway_send_status` i `gsm_gateway_health_changed` (dane: zdarzenie bramki plus
`event_id`). Zdarzenia nie giną podczas restartu Home Assistant: pozycja w dzienniku bramki jest zapamiętywana.

### SMS jako kanał powiadomień

Na stronie integracji naciśnij **Add SMS recipient** (nazwa i numer telefonu w formacie międzynarodowym). Każdy odbiorca
staje się encją notify o nazwie **SMS: nazwa** (na przykład `notify.sms_me`), obok aplikacji na Twoim telefonie
w każdym wyborze „notify”:

```yaml
action: notify.send_message
target:
  entity_id: notify.sms_me
data:
  title: Dom          # opcjonalnie, dodawany przed tekstem
  message: Alarm w korytarzu
```

Modem wysyła jeden SMS naraz, a każdy SMS kosztuje tyle, ile wynika z Twojej taryfy. Do dowolnych numerów użyj usługi
`gsm_gateway.send_sms` poniżej.

### Usługi

| Usługa | Pola | Odpowiedź |
|--------|------|-----------|
| `gsm_gateway.send_sms` | `recipient`, `message` | `status` (`sent` / `failed`), `error`, `id` |
| `gsm_gateway.send_ussd` | `code` | `text`, `status`, `session_open` |
| `gsm_gateway.ussd_reply` | `text` | jak wyżej, dla menu czekających na odpowiedź |
| `gsm_gateway.ussd_cancel` | | zamyka sesję USSD |

Numery są przekazywane jako tekst, więc `+48…` dociera bez zmian. Kod USSD może kosztować.

## Instalacja

1. HACS → trzy kropki → **Custom repositories** → dodaj `https://github.com/lexxnsk/ha-gsm-gateway`, typ **Integration**.
2. Pobierz **GSM Gateway**, zrestartuj Home Assistant.
3. **Ustawienia → Urządzenia i usługi → Dodaj integrację → GSM Gateway**: wpisz adres bramki
   (na przykład `http://192.168.1.10:8000`) i token.

Na bramce udostępnij REST API pod adresem osiągalnym dla Home Assistant (`API_PUBLISH` w `.env`) i utwórz token
z uprawnieniami `status`, `read`, `send` i `ussd`:

```env
API__TOKENS=[{"name":"home-assistant","token":"<openssl rand -hex 32>","scopes":["status","read","send","ussd"]}]
```

## Przykład

```yaml
automation:
  - alias: Przekazuj SMS-y na telefon
    triggers:
      - trigger: event
        event_type: gsm_gateway_incoming_sms
    actions:
      - action: notify.mobile_app_phone
        data:
          title: "SMS od {{ trigger.event.data.message.sender }}"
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
        data: { title: Saldo SIM, message: "{{ answer.text }}" }
```
