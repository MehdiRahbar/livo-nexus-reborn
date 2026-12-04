# Acme Billing (synthetic demo service)

A small, fictional invoicing worker used to demonstrate LIVO Release Guardian. Nothing here is real:
company, keys and endpoints are invented for testing.

## Installation

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt
```

## Usage

```bash
python -m acme_billing.worker --config config/deploy.production.json
```

## License

MIT, see `LICENSE`. Third-party components are listed in `THIRD_PARTY_NOTICES.md`.

## AI assistance

Parts of this example were drafted with AI tools (ChatGPT and Claude) and reviewed by a person.

## Limitations

The worker does not retry failed invoices and only supports one currency.
