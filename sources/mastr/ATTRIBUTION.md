# Attribution

- Source: Marktstammdatenregister, Bundesnetzagentur
- Licence: Datenlizenz Deutschland – Namensnennung – Version 2.0 (DL-DE-BY-2.0), https://www.govdata.de/dl-de/by-2-0
- Evidence: https://www.marktstammdatenregister.de/MaStR/Datendownload + LICENSE in the Zenodo ZIP (checked 2026-07-27)
- Intermediary: open-MaStR CSV conversion, Zenodo record 14783581 (concept DOI 10.5281/zenodo.6807425), `bnetza_open_mastr_2025-02-09.zip`
- Reference ontology: Open Energy Ontology (OEO), https://github.com/OpenEnergyPlatform/ontology

## Required attribution (DL-DE-BY-2.0)

> Datenquelle: Bundesnetzagentur, Marktstammdatenregister (www.marktstammdatenregister.de),
> Datenstand 9. Februar 2025, bezogen über open-MaStR (Zenodo, DOI 10.5281/zenodo.6807425).
> Lizenz: Datenlizenz Deutschland – Namensnennung – Version 2.0 (www.govdata.de/dl-de/by-2-0).
> Die Daten wurden verändert: Auswahl von Spalten, relationale Umstrukturierung und Abbildung nach RDF.

English: Data source: Bundesnetzagentur, Marktstammdatenregister, as of 9 February 2025, obtained via
open-MaStR; licence DL-DE-BY-2.0; the data were modified (column selection, relational restructuring,
mapping to RDF).

## Personal data

- The person columns of market actors (first and last name, e-mail, telephone, etc.) are not loaded (`schema.sql`, `load_mastr.py`).
- Unit locations: the register itself leaves street, house number, coordinates and unit name empty for all units up to 30 kW. That covers 4,683,489 of 4,953,448 solar units (the private rooftop range). Natural-person market actors (4,125,267) carry no street either. Larger units keep their location as published by the Bundesnetzagentur.
