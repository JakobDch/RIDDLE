# BatteryPass-12K — attribution & licence

- Source: Tosin Adewumi, Martin Karlsson, Lama Alkhaled, Marcus Liwicki
  (Luleå University of Technology, Research Center for Advanced Battery
  Technology / Machine Learning Group, EISLAB): *BatteryPass-12K: The First
  Dataset for the Novel Digital Battery Passport Conformance Task*,
  arXiv:2604.26986 (2026). Data: `https://huggingface.co/datasets/RECAT-LTU/batterypass12K`.
- Licence: CC BY 4.0 (stated in the paper and on the Hugging Face
  dataset card, as retrieved on 2026-09-28). Redistributable with attribution.
- Attribution (required): "BatteryPass-12K by Adewumi, Karlsson, Alkhaled
  and Liwicki (Luleå University of Technology), CC BY 4.0."
- Underlying real data: the six base passports are the published results of
  the Global Battery Alliance *Battery Passport MVP pilots 2024*
  (`https://www.globalbattery.org/battery-passport-mvp-pilots/`), scraped by the
  dataset authors from the public pilot pages. The GBA pages are the source of
  the company names (CATL, BYD/FinDreams, CALB, EVE Power, Sunwoda, NIO, SAIC
  Maxus, …), of the traceability and ESG indicators and of the disclaimers.

## Nature of the data — read before building questions

The passports are synthetic variations, not real passports:

- 6 real pilot passports → 2,000 variations each, generated with an LLM
  (ChatGPT 5.1) by the dataset authors and validated with an LLM judge
  (99.68 % agreement reported).
- Half of the passports were deliberately made non-conformant by injecting
  one to six inconsistencies of six types (`invalid_codes`,
  `conflicting_dates`, `unrealistic_data`, `wrong_array_length`,
  `physical_vs_traced`, `linked_values`). The label and the injected types are
  shipped in the metadata workbook and are loaded as data
  (`bp_passport.is_conformant`, `bp_inconsistency`).
- The published release contains the training and validation splits
  (10,800 passports); the 1,200-passport test split is withheld by the
  authors to avoid leakage.

Consequence for the benchmark: the same caveat as for `synthea` applies. The
schema, vocabulary and value distributions are those of real passports; the
individual records are not. Questions must not treat serial numbers, energy
values or shares as facts about real batteries.

## Privacy note

No natural persons. All named parties are companies or certification bodies
that the GBA published as pilot participants.

## Rebuild from the original source

```bash
python data/fetch_batterypass12k.py      # -> data/batterypass-12K.zip (25 MB, not in the repository)
python mapping/load_batterypass12k.py    # -> PostgreSQL database 'batterypass12k' (--host/--port)
python mapping/verify_sparql.py          # SPARQL vs SQL, 33 checks
```
