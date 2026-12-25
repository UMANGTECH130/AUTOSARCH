# AUTOSARCH

AUTOSARCH is a local search engine. Choose a public website, crawl pages that
its `robots.txt` permits, and search the resulting local index with a BM25-style
relevance score. It uses only the Python standard library.

## Requirements

- Python 3.9 or newer
- A web browser

No third-party packages or external search service are required.

## Run

From the project directory, start the server:

```sh
python app.py
```

Open <http://127.0.0.1:8000> in your browser. Enter a public website URL, choose
a page limit and crawl depth, then select **Crawl & index**. Search results
include only pages that were successfully indexed.

On Windows, `python launch_autosarch.py` starts the local server and opens the
page in your default browser. The launcher is optional; the app itself runs
with `python app.py` on Windows, macOS, and Linux.

## Index and saved sources

The search index is stored in `autosarch.db` next to the app and survives server
restarts. Crawling a website replaces its previously indexed pages; crawling a
different website preserves the other sites in the index.

The **Crawl saved links (51)** button reads the URLs in `sources.txt`, checks
each site's `robots.txt`, and tries only its seed page. It does not follow links
from those saved sources. Some sites may block crawling or return content that
cannot be indexed.

## Crawl limits and safety

- Only public HTTP/HTTPS websites on standard ports can be crawled.
- Crawling stays on the seed website's exact origin (scheme, host, and port),
  including redirects.
- AUTOSARCH checks `robots.txt`, waits between page requests, limits each
  download to 1 MB, and caps a crawl at 50 pages and depth 3.
- The saved-links action checks at most 51 seed pages, with a delay between
  websites.
- It does not sign in, bypass access controls, or crawl local/private network
  addresses.