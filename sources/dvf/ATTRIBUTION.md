# Attribution — DVF (Demandes de valeurs foncières géolocalisées)

## Source

- Dataset: Demandes de valeurs foncières géolocalisées
  https://www.data.gouv.fr/fr/datasets/demandes-de-valeurs-foncieres-geolocalisees/
- Producer of the raw data: Direction générale des Finances publiques (DGFiP),
  Ministères économiques et financiers
- Preparation/publication: Etalab / DINUM
  (NOT Cerema — its DV3F is access-restricted and is therefore ruled out)
- Download URLs: `https://files.data.gouv.fr/geo-dvf/latest/csv/{year}/full.csv.gz`
- Years loaded: 2023 and 2024 (the two most recent complete calendar
  years at the snapshot date)
- Years in the publisher's window, not loaded: 2021, 2022, 2025 (raw
  files retrieved 2026-11-04; sizes and checksums in `data/checksums.txt`)
- Snapshot date: 2026-08-08 (download); dataset page "Dernière mise à
  jour": 7 August 2026
- Rolling window: DVF keeps only a 5-year window online and is updated
  twice a year (April/October). Older years disappear from the download page.
  The state used here is determined by the snapshot date; see
  `data/DOWNLOAD.md`.

## Licence

Licence Ouverte / Open Licence version 2.0 (Etalab)
https://www.etalab.gouv.fr/wp-content/uploads/2017/04/ETALAB-Licence-Ouverte-v2.0.pdf

The licence expressly permits redistribution (quotation from the licence text,
checked 2026-08-07):

> « Le « Réutilisateur » est libre de réutiliser l'« Information » : de la
> reproduire, la copier, de l'adapter, la modifier, l'extraire et la
> transformer, [...] de la communiquer, la diffuser, la redistribuer, la
> publier et la transmettre, de l'exploiter à titre commercial [...] »

The only condition is attribution:

> Sous réserve de : « mentionner la paternité de l'« Information » : sa source
> (au moins le nom du « Concédant ») et la date de dernière mise à jour ».

### Required attribution

> Source : Direction générale des Finances publiques (DGFiP), « Demandes de
> valeurs foncières géolocalisées », mise à disposition par Etalab
> sur data.gouv.fr. Dernière mise à jour : 7 août 2026.
> Licence Ouverte / Open Licence v2.0.

## Data protection / re-identification

The dataset contains no names of buyers or sellers. The DVF FAQ
(https://app.dvf.etalab.gouv.fr/faq.html) states for re-uses that these

> « ne peuvent avoir ni pour objet ni pour effet de permettre la
> réidentification des personnes concernées »

Uncritical for this benchmark: no re-identification takes place, no personal
data are linked, and the use is purely scientific. Parcel and address
precision are nevertheless potentially indirectly identifying — the data are
therefore not held in the repository in full, but are fetched from the
primary source by script
(`data/DOWNLOAD.md`, `data/fetch_dvf.py`).

For the same reason, **dvf is the only dataset that is not part of the
Zenodo data and KG records**. Neither the tables nor the materialised graph
are republished. The fetch script and the loader rebuild the same database
from the primary source.

## Derived auxiliary table: département → NUTS3

`data/departement_nuts3.csv` (101 rows, read by `mapping/load_dvf.py`) is our own work on the basis of:

- NUTS 2021: Eurostat/GISCO, `NUTS_AT_2021.csv`
  https://gisco-services.ec.europa.eu/distribution/v2/nuts/csv/NUTS_AT_2021.csv
  © EuroGeographics for the administrative boundaries; Eurostat data are
  freely re-usable under the Eurostat copyright notice (attribution).
- Département codes/names: geo.api.gouv.fr (Etalab, Licence Ouverte 2.0)

The join runs via the name (there is no prefix rule between the INSEE code
and the NUTS code); 101/101 départements are resolved, including Corsica
(2A→FRM01, 2B→FRM02) and the DOM (971→FRY10 … 974→FRY40).

## Ontology

`endpoints/dvf/dvf.ttl` and `endpoints/dvf/re-alignment.ttl` are our own work
(CC BY 4.0). Reused third-party vocabularies are only *referenced*, not
shipped:

| Vocabulary | IRI | Licence |
|---|---|---|
| GeoSPARQL 1.1 | `http://www.opengis.net/ont/geosparql#` | OGC, open |
| W3C Core Location | `http://www.w3.org/ns/locn#` | W3C Document License |
| SKOS | `http://www.w3.org/2004/02/skos/core#` | W3C |
| Dublin Core Terms | `http://purl.org/dc/terms/` | DCMI |
| NUTS IRIs | `http://data.europa.eu/nuts/code/…` | CC BY 4.0 (EU reuse policy) |

**INSPIRE `cp` (Cadastral Parcels)** was consulted as a conceptual template
for `dvf:CadastralParcel` / `dvf:cadastralReference`, but was **NOT
imported**: the repository `inspire-eu-rdf/inspire-rdf-vocabularies` is
explicitly marked as a "draft", was never finalised and carries no discernible
licence file.

## Known coverage gaps (source, not an error)

According to the FAQ, the DGFiP does not hold the mutations of the
départements Bas-Rhin (67), Haut-Rhin (68), Moselle (57) (Livre Foncier /
droit local) or Mayotte (976):

> « La direction générale des Finances publiques [...] ne dispose pas des
> mutations des départements du Bas-Rhin, Haut-Rhin, Moselle et Mayotte. »

Measured, the years loaded accordingly contain 97 instead of 101
départements.
