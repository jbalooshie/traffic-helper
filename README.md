# traffic-helper

This program notifies you with a text message when there is traffic on your normal commute.

On the days and at the times you choose, it asks Google Maps how long your route takes with current traffic. If any part of the route is slow or jammed, or the trip is at least a minute longer than normal, you get a text at your chosen send time. If traffic is normal, no text is sent.

Built for a Raspberry Pi (tested target: Pi 3 Model A+, Raspberry Pi OS Lite 64-bit). Needs only Python 3.11+, which comes with the OS; there is nothing to `pip install`.

## 1. One-time setup of accounts

### Google Maps API key (free at this usage)

1. Go to <https://console.cloud.google.com/>, create a project and **enable billing**. Google requires a card on file, but a few checks a day stay far inside the free monthly allowance.
2. Open **APIs & Services → Library**, search for **Routes API** and click **Enable**.
3. Open **APIs & Services → Credentials → Create credentials → API key**. Copy the key.
4. Recommended: edit the key and under **API restrictions** limit it to the Routes API. You can also set a budget alert under **Billing → Budgets & alerts**, e.g. $1.

### Gmail app password (for sending texts)

1. Turn on 2-Step Verification for your Google account: <https://myaccount.google.com/security>.
2. Create an app password at <https://myaccount.google.com/apppasswords> (name it "traffic-helper"). Copy the 16-character password.

You can revoke this password at any time without changing your real Gmail password.

## 2. Install on the Pi

```sh
git clone <this repo> ~/traffic-helper
cd ~/traffic-helper
python3 traffic_helper.py --setup
```

Setup asks for:

- the days to check and default check/send times, with the option to set different times per day
- your start and destination addresses
- the API key, Gmail address and app password
- your 10-digit mobile number

It saves `config.ini` in the project folder. That file is ignored by git and readable only by your user.

Test it:

```sh
python3 traffic_helper.py --test-sms    # you should get a text within a minute or two
python3 traffic_helper.py --check-now   # prints current traffic on your route
```

Run it automatically at boot:

```sh
sed -e "s|YOUR_USERNAME|$USER|g" -e "s|PROJECT_DIR|$PWD|g" traffic-helper.service \
  | sudo tee /etc/systemd/system/traffic-helper.service
sudo systemctl daemon-reload
sudo systemctl enable --now traffic-helper
journalctl -u traffic-helper -f         # watch the log (Ctrl+C to stop watching)
```

Make sure the Pi's timezone is right (`sudo raspi-config` → Localisation Options → Timezone), since all times use the Pi's clock.

## 3. Configuration

Edit `config.ini` directly or re-run `--setup`. Changes are picked up before the next check; no restart is needed.

```ini
[schedule]
# day = check_time, send_time   (24-hour clock; remove a line to skip that day)
mon = 07:00, 07:15
tue = 06:30, 06:45
```

- **check_time**: when to look at traffic.
- **send_time**: when to send the text if there is traffic. If it's the same as the check time, the text goes out right away.
- **via** (under `[route]`): optional `|`-separated places, e.g. `I-95 N | Main St & 5th Ave`. Use it if Google would otherwise pick a different route than the one you drive.

If a traffic check fails three times in a row (no internet, bad API key), the app sends a "traffic check failed" text, so silence always means "no traffic".

## About the text messages (email-to-SMS)

Texts are sent as an email from your Gmail account to your carrier's email-to-text address. T-Mobile's is `<10-digit number>@tmomail.net`, and the carrier delivers it as a normal text. It's free, but be aware:

- **Carriers can retire these gateways.** AT&T shut theirs down in 2025. If texts stop arriving after `--test-sms` used to work, this is the likely cause.
- **No delivery receipt.** Gmail confirms only that it sent the email. A carrier spam filter can occasionally delay or drop a message.
- **Texts show an email-style sender,** and replying does nothing.

**Fallback:** if the gateway stops working, set `sms_gateway_address` to your own email address to get alerts as email instead.

Other carriers' gateways: Verizon `number@vtext.com`, US Cellular `number@email.uscc.net`. Check your carrier for current support.

## Limitations

Google's API reports traffic speed, not accident reports. An accident is detected only when it slows traffic on your route.

## Development

```sh
python3 -m unittest -v
```
