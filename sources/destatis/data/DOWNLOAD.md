# Download — destatis GENESIS-Online (EVAS 43312)

```bash
export DESTATIS_TOKEN=<your token>      # Windows: set DESTATIS_TOKEN=...
python data/fetch_destatis.py
```

Produces `data/43312-0001.csv` and `data/43312-0002.csv` (flat CSV, UTF-8).
Both files are redistributed with the benchmark's raw data; DL-DE-BY-2.0
expressly permits redistribution (see ATTRIBUTION.md), so the dataset is
reproducible without a token.

## Token

Free of charge after registration at <https://genesis.destatis.de/> →
log in → bottom left "Webservice (API)". Registration is mandatory since
19.05.2025; there is no anonymous GAST/GAST access.

The token is not stored in any file. It is read only from the environment
variable `DESTATIS_TOKEN`.

## Access route (retrieval of 2026-08-08)

The working call differs from the API documentation found online:

| Variant | Result |
|---|---|
| `https://www-genesis.destatis.de/genesisWS/rest/2020/...` | 307 redirect to `genesis.destatis.de` |
| GET on a service | 302 to the web interface → HTML instead of JSON |
| POST, token as body field `username=` / `token=` / `apitoken=` | `{"Code":15, ... Zugangsdaten nicht erkannt}` |
| POST, `Authorization: Bearer <token>` | `Code 15` |
| POST with empty body | proxy error "Length Required" |
| POST + header `username: <token>` + body `application/x-www-form-urlencoded` | works |

That is:

```
POST https://genesis.destatis.de/genesisWS/rest/2020/data/tablefile
Header:  username: <TOKEN>
         Content-Type: application/x-www-form-urlencoded
Body:    name=43312-0001&area=all&format=ffcsv&compress=false
         &language=de&startyear=1900
```

The response is a ZIP with a CSV inside (also with `compress=false`);
`fetch_destatis.py` unpacks it.

Two further points:

1. `helloworld/logincheck` is not suitable as an access test. The service
   reports `{"Username":"GAST"}` even with a valid token, because it does not
   evaluate tokens. The reliable test is an actual data retrieval.
2. The token belongs in the HTTP header, not in the body. The error message
   Code 15 names the header ("der Header Ihres Requests enthält nicht alle
   notwendigen Angaben").

## Format `ffcsv`

"Flat file CSV": long format, one row per observation, with code and German
label per dimension, which is the structure the qb: model needs.
Semicolon-separated, UTF-8 with BOM, comma as decimal separator (`3743,622`).

Missing-value markers: `.` = to be kept confidential, `...` = figure will
become available later, `-` = nothing present.

## Scope and checksums (retrieval 2026-08-08)

| File | Rows (incl. header) | Bytes | SHA-256 (beginning) |
|---|---|---|---|
| `43312-0001.csv` | 14,905 | 3,421,363 | `003bd157ff58f597…` |
| `43312-0002.csv` | 13,321 | 2,884,619 | `de391be16fc17f87…` |

The monthly survey is updated retrospectively; a repeated retrieval may
deliver different values than this snapshot.

## Tables under EVAS 43312

The catalogue retrieval (`catalogue/tables`, `selection=43312*`) returns
exactly these two tables.

EVAS 43531 is "Energieverwendung im Verarbeitenden Gewerbe" and has nothing to
do with electricity feed-in; incorrect assignments of it circulate on the web.

## Regional tables (federal state/district) — not included

Regional aggregates are at regionalstatistik.de (regional database of the
federal states). The GENESIS token does not apply there: the same call against
`www.regionalstatistik.de/genesisws/rest/2020/...` responds with
`{"Code":2, ... Bitte prüfen und korrigieren Sie Ihren Nutzernamen bzw. das
Passwort}`. The regional database requires a separate account. The region here
is therefore exclusively NUTS-0 (Germany); a `mastr` join over federal states
is not possible with this dataset.
