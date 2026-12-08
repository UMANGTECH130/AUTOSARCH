# AUTOSARCH

AUTOSARCH is a small search engine that runs on your computer. It crawls a
website you choose, stores a local text index, and ranks matching pages with
a BM25-style relevance score.

## Run

On this computer, double-click **AUTOSARCH** on the Desktop. It starts the
local server if needed and opens the search page without requiring CMD.

If the shortcut is unavailable:

   ```powershell
   cd "$env:USERPROFILE\new project"
   python app.py
   ```

Open http://127.0.0.1:8000 in your browser. Enter one public website URL, choose
a page limit and crawl depth, and select **Crawl & index**. Search only returns
pages that were successfully indexed.

The index is stored locally in `autosarch.db` and is available again when the
server restarts. Crawling the same website replaces its previously indexed
pages; crawling another website keeps the existing index.

`sources.txt` contains the 50 supplied website URLs plus the YouTube URL that
was already in the browser form. Select **Crawl saved links (51)** in the app
to check each source's robots.txt and index at most its seed page. Sites that
disallow crawling or do not return HTML will be skipped.

## Crawl limits

- Only public HTTP/HTTPS websites on standard ports can be crawled.
- Crawling stays on the exact origin (scheme, host, and port) of the seed URL.
- AUTOSARCH checks and follows `robots.txt`, uses a short delay between pages,
  limits each page download to 1 MB, and caps a crawl at 50 pages and depth 3.
- The saved-links action is limited to 51 seed pages total, one per saved URL,
  with a delay between websites; it does not follow links from those pages.
- It does not sign in, bypass access controls, or crawl local/private network
  addresses.