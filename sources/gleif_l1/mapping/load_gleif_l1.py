# -*- coding: utf-8 -*-
"""Loads a GLEIF LEI Level 1 CSV (LEI-CDF 3.1, golden copy or delta) into PostgreSQL.

Streams the zipped CSV row by row and writes the 7 normalised tables with
COPY in batches, so the full golden copy (3.48 M records, 5 GB CSV) loads
without holding the file in memory. One transaction: either the whole file
is loaded or the old tables stay untouched.

    python load_gleif_l1.py --zip <golden-copy.csv.zip>        # full register
    python load_gleif_l1.py                                     # delta test sample data/lei2-last-day.csv.zip (not included)

Connection: GLEIF_PGHOST / GLEIF_PGPORT / GLEIF_PGDB (default 127.0.0.1:55432/gleif).

The DROP ... CASCADE below also drops the partition views p_gleif_l1_*
(partitions/build_partitions.py), which select from these tables. Rebuild them
afterwards: `python partitions/build_partitions.py gleif_l1`.
The GLEIF Level 2 tables in the same database are not touched.
"""
import argparse
import csv
import io
import os
import sys
import time
import zipfile

import psycopg2

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
csv.field_size_limit(10_000_000)

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TABLES = ["lei_event_field", "lei_event", "lei_successor", "lei_other_name",
          "lei_address", "lei_other_validation_authority", "lei_entity"]
BATCH = 50_000   # LEI records per COPY round

ap = argparse.ArgumentParser()
ap.add_argument("--zip", default=os.path.join(BASE, "data", "lei2-last-day.csv.zip"))
a = ap.parse_args()
DSN = dict(host=os.environ.get("GLEIF_PGHOST", "127.0.0.1"),
           port=int(os.environ.get("GLEIF_PGPORT", "55432")),
           dbname=os.environ.get("GLEIF_PGDB", "gleif"), user="riddle", password="riddle")

z = zipfile.ZipFile(a.zip)
name = [n for n in z.namelist() if n.endswith(".csv")][0]
rdr = csv.reader(io.TextIOWrapper(z.open(name), encoding="utf-8-sig", newline=""))
header = next(rdr)
idx = {h: i for i, h in enumerate(header)}
print(f"CSV: {name}, {len(header)} columns")


def v(row, col):
    i = idx.get(col)
    if i is None or i >= len(row):
        return None
    s = row[i].strip()
    return s if s else None


def extract(row, out):
    """Appends the rows of one LEI record to the per-table lists in `out`."""
    lei = v(row, "LEI")
    if not lei:
        return False
    out["lei_entity"].append((
        lei, v(row, "Entity.LegalName"), v(row, "Entity.LegalName.xmllang"),
        v(row, "Entity.LegalJurisdiction"), v(row, "Entity.LegalForm.EntityLegalFormCode"),
        v(row, "Entity.LegalForm.OtherLegalForm"), v(row, "Entity.EntityCategory"),
        v(row, "Entity.EntitySubCategory"), v(row, "Entity.EntityStatus"),
        v(row, "Entity.EntityCreationDate"), v(row, "Entity.EntityExpirationDate"),
        v(row, "Entity.EntityExpirationReason"),
        v(row, "Entity.RegistrationAuthority.RegistrationAuthorityID"),
        v(row, "Entity.RegistrationAuthority.RegistrationAuthorityEntityID"),
        v(row, "Entity.RegistrationAuthority.OtherRegistrationAuthorityID"),
        v(row, "Registration.InitialRegistrationDate"), v(row, "Registration.LastUpdateDate"),
        v(row, "Registration.RegistrationStatus"), v(row, "Registration.NextRenewalDate"),
        v(row, "Registration.ManagingLOU"), v(row, "Registration.ValidationSources"),
        v(row, "Registration.ValidationAuthority.ValidationAuthorityID"),
        v(row, "Registration.ValidationAuthority.ValidationAuthorityEntityID"),
        v(row, "Registration.ValidationAuthority.OtherValidationAuthorityID"),
        v(row, "ConformityFlag"),
        # Entity.AssociatedEntity (fund manager / fund family)
        v(row, "Entity.AssociatedEntity.type"), v(row, "Entity.AssociatedEntity.AssociatedLEI"),
        v(row, "Entity.AssociatedEntity.AssociatedEntityName"),
        v(row, "Entity.AssociatedEntity.AssociatedEntityName.xmllang"),
    ))

    addr = out["lei_address"]
    for kind, pfx in [("LEGAL", "Entity.LegalAddress"),
                      ("HEADQUARTERS", "Entity.HeadquartersAddress")]:
        if v(row, f"{pfx}.FirstAddressLine") or v(row, f"{pfx}.City"):
            addr.append((lei, kind, 1, None, v(row, f"{pfx}.xmllang"),
                         v(row, f"{pfx}.FirstAddressLine"),
                         v(row, f"{pfx}.AdditionalAddressLine.1"),
                         v(row, f"{pfx}.AdditionalAddressLine.2"),
                         v(row, f"{pfx}.AdditionalAddressLine.3"),
                         v(row, f"{pfx}.AddressNumber"),
                         v(row, f"{pfx}.AddressNumberWithinBuilding"),
                         v(row, f"{pfx}.MailRouting"), v(row, f"{pfx}.City"),
                         v(row, f"{pfx}.Region"), v(row, f"{pfx}.Country"),
                         v(row, f"{pfx}.PostalCode")))
    for k in range(1, 6):
        p = f"Entity.OtherAddresses.OtherAddress.{k}"
        if v(row, f"{p}.FirstAddressLine") or v(row, f"{p}.City"):
            addr.append((lei, "OTHER", k, v(row, f"{p}.type"), v(row, f"{p}.xmllang"),
                         v(row, f"{p}.FirstAddressLine"),
                         v(row, f"{p}.AdditionalAddressLine.1"),
                         v(row, f"{p}.AdditionalAddressLine.2"),
                         v(row, f"{p}.AdditionalAddressLine.3"),
                         v(row, f"{p}.AddressNumber"),
                         v(row, f"{p}.AddressNumberWithinBuilding"),
                         v(row, f"{p}.MailRouting"), v(row, f"{p}.City"),
                         v(row, f"{p}.Region"), v(row, f"{p}.Country"),
                         v(row, f"{p}.PostalCode")))
        p = f"Entity.TransliteratedOtherAddresses.TransliteratedOtherAddress.{k}"
        if v(row, f"{p}.FirstAddressLine") or v(row, f"{p}.City"):
            addr.append((lei, "TRANSLITERATED_OTHER", k, v(row, f"{p}.type"),
                         v(row, f"{p}.xmllang"), v(row, f"{p}.FirstAddressLine"),
                         v(row, f"{p}.AdditionalAddressLine.1"),
                         v(row, f"{p}.AdditionalAddressLine.2"),
                         v(row, f"{p}.AdditionalAddressLine.3"),
                         v(row, f"{p}.AddressNumber"),
                         v(row, f"{p}.AddressNumberWithinBuilding"),
                         v(row, f"{p}.MailRouting"), v(row, f"{p}.City"),
                         v(row, f"{p}.Region"), v(row, f"{p}.Country"),
                         v(row, f"{p}.PostalCode")))

    for k in range(1, 6):
        val = v(row, f"Entity.OtherEntityNames.OtherEntityName.{k}")
        if val:
            out["lei_other_name"].append((lei, "OTHER", k, val,
                        v(row, f"Entity.OtherEntityNames.OtherEntityName.{k}.type"),
                        v(row, f"Entity.OtherEntityNames.OtherEntityName.{k}.xmllang")))
        b = f"Entity.TransliteratedOtherEntityNames.TransliteratedOtherEntityName.{k}"
        val = v(row, b)
        if val:
            out["lei_other_name"].append((lei, "TRANSLITERATED", k, val, v(row, b + ".type"),
                                          v(row, b + ".xmllang")))

    for k in range(1, 6):
        b = f"Entity.LegalEntityEvents.LegalEntityEvent.{k}"
        et = v(row, f"{b}.LegalEntityEventType")
        if not et:
            continue
        out["lei_event"].append((lei, k, et, v(row, f"{b}.event_status"),
                    v(row, f"{b}.LegalEntityEventEffectiveDate"),
                    v(row, f"{b}.LegalEntityEventRecordedDate"),
                    v(row, f"{b}.ValidationDocuments"), v(row, f"{b}.ValidationReference"),
                    v(row, f"{b}.group_id"), v(row, f"{b}.group_type"),
                    v(row, f"{b}.group_sequence_no")))
        for j in range(1, 6):
            af = v(row, f"{b}.AffectedFields.{j}.AffectedField")
            xp = v(row, f"{b}.AffectedFields.{j}.field_xpath")
            if af or xp:
                out["lei_event_field"].append((lei, k, j, af, xp))

    for k in range(1, 6):
        sl = v(row, f"Entity.SuccessorEntity.{k}.SuccessorLEI")
        sn = v(row, f"Entity.SuccessorEntity.{k}.SuccessorEntityName")
        if sl or sn:
            out["lei_successor"].append((lei, k, sl, sn))

    for k in range(1, 6):
        b = f"Registration.OtherValidationAuthorities.OtherValidationAuthority.{k}"
        va = v(row, f"{b}.ValidationAuthorityID")
        if va:
            out["lei_other_validation_authority"].append(
                (lei, k, va, v(row, f"{b}.ValidationAuthorityEntityID")))
    return True


def copy_rows(cur, table, rows):
    """COPY a list of tuples; None -> NULL (unquoted empty field in CSV format)."""
    if not rows:
        return
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerows(rows)
    buf.seek(0)
    cur.copy_expert(f"COPY {table} FROM STDIN WITH (FORMAT csv)", buf)


conn = psycopg2.connect(**DSN)
conn.autocommit = False
cur = conn.cursor()
for t in TABLES:
    cur.execute(f"DROP TABLE IF EXISTS {t} CASCADE")
cur.execute(open(os.path.join(BASE, "mapping", "schema.sql"), encoding="utf-8").read())
print("[OK] schema created")

totals = {t: 0 for t in TABLES}
out = {t: [] for t in TABLES}
n_rec = n_skip = 0
t0 = time.time()


def flush():
    # parent table first (no FKs, but keeps the order readable)
    for t in ["lei_entity", "lei_address", "lei_other_name", "lei_event",
              "lei_event_field", "lei_successor", "lei_other_validation_authority"]:
        copy_rows(cur, t, out[t])
        totals[t] += len(out[t])
        out[t].clear()


for row in rdr:
    if extract(row, out):
        n_rec += 1
    else:
        n_skip += 1
    if n_rec and n_rec % BATCH == 0 and out["lei_entity"]:
        flush()
        print(f"  {n_rec:>9,} records  {time.time()-t0:6.0f} s", flush=True)
flush()
cur.execute("ANALYZE")
conn.commit()

print(f"[OK] {n_rec:,} records loaded, {n_skip} rows without LEI skipped, {time.time()-t0:.0f} s")
print("[OK] " + " ".join(f"{t}={totals[t]}" for t in
      ["lei_entity", "lei_address", "lei_other_name", "lei_event", "lei_event_field",
       "lei_successor", "lei_other_validation_authority"]))
cur.close()
conn.close()
