#!/usr/bin/env python3
"""Build the CELEX -> ELI crosswalk for the TED legal-basis link to eurlex.

A CELEX number does not determine the ELI IRI: `32014L0024` becomes
`.../eli/dir/2014/24/oj`, `32007R1370` becomes `.../eli/reg/2007/1370/oj` (the
sector/type letter maps to a word, and the serial number loses its leading zeros).
Only the publisher knows the pairing, so it is looked up in the ../../eurlex
snapshot rather than computed.

Values that are not CELEX numbers (BT-01 also allows the token `other`, and
national codes appear in cac:ProcurementLegislationDocumentReference) get no
row here, so such a legal basis stays unmatched.

Usage:  python build_legal_basis_crosswalk.py
Writes: legal_basis_crosswalk.csv  (celex, eli_iri, resource_type)
"""
import csv
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
EURLEX = os.path.join(HERE, "..", "..", "eurlex", "data", "legal_act.csv")
OUT = os.path.join(HERE, "legal_basis_crosswalk.csv")

CELEX_RE = re.compile(r"^[1-9CEG]\d{4}[A-Z]{1,2}\d{4}(\(\d+\))?$")


def main():
    rows = []
    seen = set()
    with open(EURLEX, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            celex = (r.get("celex") or "").strip()
            iri = (r.get("eli_iri") or r.get("work_iri") or "").strip()
            if not celex or not iri or celex in seen:
                continue
            # Only ELI IRIs are useful as a federation target; Cellar-only works
            # (no ELI minted) are skipped rather than faked.
            if "/eli/" not in iri:
                continue
            seen.add(celex)
            rows.append({"celex": celex, "eli_iri": iri,
                         "resource_type": (r.get("resource_type") or "").strip()})

    rows.sort(key=lambda x: x["celex"])
    with open(OUT, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["celex", "eli_iri", "resource_type"])
        w.writeheader()
        w.writerows(rows)

    malformed = [r["celex"] for r in rows if not CELEX_RE.match(r["celex"])]
    print(f"{len(rows)} CELEX->ELI pairs written to {OUT}")
    print(f"  non-standard CELEX patterns kept as-is: {len(malformed)}")
    if malformed[:5]:
        print(f"  e.g. {malformed[:5]}")


if __name__ == "__main__":
    main()
