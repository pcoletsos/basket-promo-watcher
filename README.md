# coupons-find

Small Playwright helper that opens a basket page, listens to all network responses, and prints anything that looks like a promotion or coupon code.

## Setup
```bash
cd coupons-find
python -m venv .venv
.venv\Scripts\activate   # On PowerShell
pip install -r requirements.txt
python -m playwright install chromium
```

## Run
```bash
python coupon_sniffer.py "https://your-site.example/cart" --headful --stay 20 --keyword loyalty
```
- `--headful` lets you log in or click around; omit for headless.
- `--stay` is how many seconds to keep listening after load (default 12).
- Add `--keyword` (can repeat) to watch for custom field names.
- Use `--json-only` to ignore JS/CSS/HTML responses if results are noisy.
- You can skip passing CLI args by creating a `config.json` (ignored by git) from the provided `config.example.json`; fields: `url`, `stay`, `headful`, `json_only`, `keywords`, and optional `credentials`.

The script prints responses whose JSON/text bodies contain promo-related keywords or code-looking values (e.g., SAVE10, ABCD-1234).

## Config file
1. Copy `config.example.json` to `config.json`.
2. Fill in your basket URL and any credentials you need for manual login. (The script does not auto-login but keeps them handy.)
3. Run `python coupon_sniffer.py` from `coupons-find`; it will pick up `config.json` automatically.

## Notes
- Interact with the basket (add items, apply code) while it listens; more requests usually reveal promo data.
- Outputs only include text/JSON responses to avoid binaries.
- You can adjust patterns in `coupon_sniffer.py` (`DEFAULT_KEYWORDS`, `COUPON_PATTERN`) if your API uses different naming.
