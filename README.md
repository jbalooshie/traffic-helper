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

Run it automatically at boot. Run these from the project folder as your normal user (not as root or after `sudo su`):

```sh
sed -e "s|YOUR_USERNAME|$(whoami)|g" -e "s|PROJECT_DIR|$PWD|g" traffic-helper.service \
  | sudo tee /etc/systemd/system/traffic-helper.service
sudo systemctl daemon-reload
sudo systemctl enable --now traffic-helper
sudo journalctl -u traffic-helper -f    # watch the log (Ctrl+C to stop watching)
```

Don't edit `YOUR_USERNAME` or `PROJECT_DIR` in `traffic-helper.service` yourself. The `sed` command fills them in with your username and the project folder's path when it installs the file. If `systemctl status traffic-helper` shows `status=217/USER`, the `User=` line in `/etc/systemd/system/traffic-helper.service` doesn't match your username (`whoami`); rerun the commands above.

Make sure the Pi's timezone is right (`sudo raspi-config` → Localisation Options → Timezone), since all times use the Pi's clock.

## 3. Configuration

Edit `config.ini` directly or re-run `--setup`. Changes are picked up before the next check; no restart is needed. One exception: the app picks its next check time in advance, so a new `[schedule]` time takes effect only after that check runs. To move the check that's already scheduled (for example, today's), restart the service: `sudo systemctl restart traffic-helper`.

```ini
[schedule]
# day = check_time, send_time   (24-hour clock; remove a line to skip that day)
mon = 07:00, 07:15
tue = 06:30, 06:45
```

- **check_time**: when to look at traffic.
- **send_time**: when to send the text if there is traffic. If it's the same as the check time, the text goes out right away.
- **via** (under `[route]`): optional. See [Pinning your route with `via`](#pinning-your-route-with-via) below.

### Pinning your route with `via`

By default Google checks whichever route is fastest at that moment, which may not be the one you drive. `via` lists places your route must pass through, keeping the traffic check on your usual roads. Leave it empty if Google's default route is already yours.

**Each entry must be a single point that Google can find**, such as an intersection, interchange, business or full address. It cannot be a whole road: Google turns each entry into one spot on the map, and a road name like `Highway 1 N` or `Route 2` either can't be found or lands somewhere unexpected.

Rules:

- Separate entries with `|`. List them in the order you drive past them.
- Name an intersection with `&` between the two roads.
- Always add the city and state, e.g. `, Anytown, ST`. Without them Google may pick a same-named place elsewhere.
- Don't use `/` inside an entry, and don't add directions like `W` or `N`.
- Use as few entries as possible. One or two points where your route differs from Google's choice are usually enough.

| Don't write | Write instead |
| --- | --- |
| `Highway 1 N` | `Highway 1 & Highway 2, Anytown, ST` (an interchange you use) |
| `Highway 2/Route 3` | Two separate entries, one per interchange |
| `Route 3` | `Route 3 & Main St, Anytown, ST` |

Example:

```ini
via = Highway 1 & Highway 2, Anytown, ST | Route 3 & Main St, Anytown, ST
```

These examples only show the format. Choose points on your actual route.

**To check your entries:** paste each one into the Google Maps search box. It should drop a pin at the spot you mean. Then run `python3 traffic_helper.py --check-now`. If you get `Google returned no route; check the origin/destination addresses`, at least one entry couldn't be found. Empty the `via` line, confirm `--check-now` works, then add the entries back one at a time to find the bad one.

### When a check fails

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
