# AUTOSARCH

AUTOSARCH is a small search engine that crawls public websites, respects their
`robots.txt` rules, and ranks indexed pages with a BM25-style score. It uses
only the Python standard library.

## Requirements

- Python 3.9 or newer
- A web browser

## Run locally

Start the server with `python app.py`, then open <http://127.0.0.1:8000>.
On Windows, `python launch_autosarch.py` starts the server and opens the page.

By default, the search index is stored in `autosarch.db` beside the app. Set
`AUTOSARCH_DATA_DIR` to use another data directory. On a host, set `PORT` to
the port provided by the hosting service and keep the data directory on
persistent storage. The local server listens on the computer's network
interfaces so a phone on the same trusted Wi-Fi can connect.

## Saved sources

The **Crawl saved links** action reads URLs from `sources.txt`, checks each
site's `robots.txt`, and tries one seed page per URL. Sites that disallow
crawling or do not return HTML are skipped.

## Public hosting on Render

The repository includes a `render.yaml` deployment blueprint. In Render, choose
**New > Blueprint**, connect `UMANGTECH130/AUTOSARCH`, and deploy the `autosarch`
service. The blueprint configures HTTPS, a persistent disk for the SQLite
index, and a generated crawl-admin key. Its plan requires persistent-disk
support and may incur hosting charges.

Search is public. Crawling requires the `AUTOSARCH_ADMIN_TOKEN` from the Render
service environment; the website shows a private key field for owner-run
crawls. Do not publish or share that key. The local database is not uploaded to
GitHub; the hosted index starts empty and is populated by crawling allowed
public pages.

## Android app

The `mobile-android` folder contains a WebView app. It accepts an HTTPS hosted
server URL, or an HTTP private IPv4 address for a computer on the same Wi-Fi.
Once the Render HTTPS URL is ready, build an APK that opens it automatically:

```powershell
cd mobile-android
.\gradlew.bat assembleDebug "-PautosarchServerUrl=https://your-service.onrender.com"
```

Replace the example with the service's real HTTPS URL. The APK is written to
`app/build/outputs/apk/debug/app-debug.apk`. Without the build property, the
app asks for the server URL on first launch. For local Wi-Fi, enter the
computer's private IPv4 address with port 8000, such as
`http://192.168.1.10:8000`; the actual address depends on the Wi-Fi network.

## Crawl limits and safety

- Only public HTTP/HTTPS websites on standard ports can be crawled.
- Crawling stays on the exact origin (scheme, host, and port) of the seed URL,
  including redirects.
- AUTOSARCH checks `robots.txt`, waits between page requests, and limits each
  download to 1 MB. A crawl is capped at 100,000 pages and depth 3.
- Saved-source crawling checks at most 100,000 seed pages, one per URL, with a
  delay between websites. It does not follow links from those seed pages.
- The crawler does not sign in, bypass access controls, or crawl local/private
  network addresses.
