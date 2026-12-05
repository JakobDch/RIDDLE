# -*- coding: utf-8 -*-
"""Loads OCDS releases (Paraguay DNCP) normalised into Postgres.

Tables beyond the core entities (see ../MODELING.md):
  * ocds_release: number_of_tenderers, procuring_entity_id, planning budget
    (amount, currency, description)
  * ocds_item: unit price (unit.value), additional classifications (UNSPSC)
    in ocds_item_classification
  * ocds_award_lot: lots of an award (via the award items' relatedLot)
  * ocds_contract: contracts (value, signature date, period, status, award)
  * ocds_transaction: contracts[].implementation.transactions (payments)
  * ocds_bid, ocds_bid_tenderer, ocds_bid_lot: bids.details (status, value,
    tenderers; lots via the tender items the bid items refer to)
  * contracts are keyed by (ocid, contract id); each record is a compiled
    release, so a contract id occurs once per record (0 repeats in the file).
    27,302 contracts[] entries carry only id + implementation.financialProgress;
    they stay in ocds_contract (no award, value, status, date, transactions).
"""
import sys, os, json, re, gzip

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
SRC = os.path.join(BASE, "data", "paraguay_sample.jsonl.gz")
DSN = dict(host="127.0.0.1", port=55432, dbname="ocds", user="riddle", password="riddle")

MAX_RECORDS = int(os.environ.get("OCDS_MAX", "100000"))

TABLES = ["ocds_release", "ocds_release_tag", "ocds_party", "ocds_party_role", "ocds_lot",
          "ocds_item", "ocds_item_classification", "ocds_award", "ocds_award_supplier",
          "ocds_award_lot", "ocds_contract", "ocds_transaction", "ocds_bid",
          "ocds_bid_tenderer", "ocds_bid_lot"]
NEW_TABLES = TABLES[-4:]


def ts(v):
    if not v:
        return None
    s = str(v)
    return s if re.match(r"^\d{4}-\d{2}-\d{2}", s) else None


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def integer(v):
    v = num(v)
    return int(v) if v is not None else None


def g(d, *path, default=None):
    cur = d
    for p in path:
        if not isinstance(cur, dict):
            return default
        cur = cur.get(p)
        if cur is None:
            return default
    return cur


DOC_AWARD = re.compile(r"/proveedor-adjudicado/([^/]+)/")


def merge_split_contracts(contracts):
    """Merge a contract the publisher split into two objects within one record.

    One case in the 2026 file (ocds-03ad3f-483056-1): an object with id and the
    signed-contract documents but no awardID/value/status, and an object without
    id carrying awardID, value, period and status. The documents' URLs contain the
    award id (.../proveedor-adjudicado/{awardID}/...), which identifies the pair.
    The id-less object's fields fill the missing fields of the id-bearing one.
    """
    idless = [c for c in contracts if c.get("id") is None and c.get("awardID") is not None]
    if not idless:
        return contracts
    out, used = [], set()
    for c in contracts:
        if c.get("id") is not None and c.get("awardID") is None:
            awards = {m.group(1) for doc in c.get("documents") or []
                      for m in [DOC_AWARD.search(str(doc.get("url") or ""))] if m}
            hit = [x for x in idless if str(x["awardID"]) in awards and id(x) not in used]
            if len(hit) == 1:
                used.add(id(hit[0]))
                c = dict(c)
                for k, v in hit[0].items():
                    c.setdefault(k, v)
        out.append(c)
    return [c for c in out if id(c) not in used]


def extract(src=SRC, max_records=MAX_RECORDS):
    out = {t: [] for t in TABLES}
    seen = {t: set() for t in TABLES}

    def add(t, key, row):
        if key not in seen[t]:
            seen[t].add(key)
            out[t].append(row)

    n = 0
    with gzip.open(src, "rt", encoding="utf-8") as f:
        for line in f:
            if n >= max_records:
                break
            try:
                d = json.loads(line)
            except json.JSONDecodeError:
                continue
            ocid = d.get("ocid")
            if not ocid or ocid in seen["ocds_release"]:
                continue
            n += 1
            t = d.get("tender") or {}
            budget = g(d, "planning", "budget") or {}
            bamount = budget.get("amount")
            add("ocds_release", ocid, (
                ocid, d.get("id"), ts(d.get("date")), d.get("language"),
                d.get("initiationType"), g(d, "buyer", "id"),
                t.get("id"), t.get("title"), t.get("status"), t.get("statusDetails"),
                t.get("procurementMethod"), t.get("procurementMethodDetails"),
                t.get("mainProcurementCategory"), t.get("awardCriteria"),
                t.get("submissionMethod") if isinstance(t.get("submissionMethod"), str)
                else (", ".join(t.get("submissionMethod") or []) or None),
                ts(t.get("datePublished")),
                num(g(t, "value", "amount")), g(t, "value", "currency"),
                ts(g(t, "tenderPeriod", "startDate")), ts(g(t, "tenderPeriod", "endDate")),
                ts(g(t, "awardPeriod", "startDate")), ts(g(t, "awardPeriod", "endDate")),
                t.get("hasEnquiries"),
                integer(t.get("numberOfTenderers")),
                g(t, "procuringEntity", "id"),
                num(bamount.get("amount")) if isinstance(bamount, dict) else num(bamount),
                bamount.get("currency") if isinstance(bamount, dict) else None,
                budget.get("description")))
            for tag in d.get("tag", []) or []:
                add("ocds_release_tag", (ocid, tag), (ocid, tag))
            for p in d.get("parties", []) or []:
                pid = p.get("id")
                if not pid:
                    continue
                addr = p.get("address") or {}
                add("ocds_party", (ocid, str(pid)), (
                    ocid, str(pid), p.get("name"),
                    g(p, "identifier", "scheme"), g(p, "identifier", "id"),
                    g(p, "identifier", "legalName"),
                    addr.get("countryName"), addr.get("region"),
                    addr.get("locality"), addr.get("streetAddress")))
                for r in p.get("roles", []) or []:
                    add("ocds_party_role", (ocid, str(pid), r), (ocid, str(pid), r))
            for lot in t.get("lots", []) or []:
                lid = lot.get("id")
                if lid is None:
                    continue
                add("ocds_lot", (ocid, str(lid)), (
                    ocid, str(lid), lot.get("title"), lot.get("description"),
                    lot.get("status"), num(g(lot, "value", "amount")),
                    g(lot, "value", "currency")))
            for it in t.get("items", []) or []:
                iid = it.get("id")
                if iid is None:
                    continue
                add("ocds_item", (ocid, str(iid)), (
                    ocid, str(iid),
                    str(it.get("relatedLot")) if it.get("relatedLot") is not None else None,
                    it.get("description"), num(it.get("quantity")),
                    g(it, "unit", "name"),
                    g(it, "classification", "scheme"), g(it, "classification", "id"),
                    g(it, "classification", "description"),
                    num(g(it, "unit", "value", "amount")),
                    g(it, "unit", "value", "currency")))
                for ac in it.get("additionalClassifications") or []:
                    if ac.get("scheme") and ac.get("id") is not None:
                        k = (ocid, str(iid), ac["scheme"], str(ac["id"]))
                        add("ocds_item_classification", k, k + (ac.get("description"),))
            for aw in d.get("awards", []) or []:
                aid = aw.get("id")
                if aid is None:
                    continue
                add("ocds_award", (ocid, str(aid)), (
                    ocid, str(aid), ts(aw.get("date")), aw.get("status"),
                    num(g(aw, "value", "amount")), g(aw, "value", "currency")))
                for sp in aw.get("suppliers", []) or []:
                    sid = sp.get("id")
                    if sid is not None:
                        k = (ocid, str(aid), str(sid))
                        add("ocds_award_supplier", k, k + (sp.get("name"),))
                for it in aw.get("items") or []:
                    if it.get("relatedLot") is not None:
                        k = (ocid, str(aid), str(it["relatedLot"]))
                        add("ocds_award_lot", k, k)
            contracts = merge_split_contracts(d.get("contracts", []) or [])
            for ct in contracts:
                cid = ct.get("id")
                if cid is None:
                    continue                    # 382 empty contract objects without id
                add("ocds_contract", (ocid, str(cid)), (
                    ocid, str(cid),
                    str(ct.get("awardID")) if ct.get("awardID") is not None else None,
                    ct.get("status"), ct.get("statusDetails"), ts(ct.get("dateSigned")),
                    num(g(ct, "value", "amount")), g(ct, "value", "currency"),
                    ts(g(ct, "period", "startDate")), ts(g(ct, "period", "endDate"))))
                for tx in g(ct, "implementation", "transactions") or []:
                    if tx.get("id") is None:
                        continue
                    add("ocds_transaction", (ocid, str(tx["id"])), (
                        ocid, str(tx["id"]), str(cid),
                        ts(tx.get("date")), ts(tx.get("requestDate")),
                        num(g(tx, "value", "amount")), g(tx, "value", "currency"),
                        g(tx, "payer", "id"), g(tx, "payer", "name"),
                        g(tx, "payee", "id"), g(tx, "payee", "name"),
                        tx.get("sourceSystem"), tx.get("financialCode")))
            # bids extension: bids.details[]; 2,888 entries without id (3 processes)
            # are skipped: 2,885 carry only items, 3 only status + tenderer
            item_lot = {str(it.get("id")): it.get("relatedLot") for it in t.get("items", []) or []}
            for bd in g(d, "bids", "details") or []:
                bid = bd.get("id")
                if bid is None:
                    continue
                add("ocds_bid", (ocid, str(bid)), (
                    ocid, str(bid), bd.get("status"),
                    num(g(bd, "value", "amount")), g(bd, "value", "currency")))
                for tn in bd.get("tenderers") or []:
                    if tn.get("id") is not None:
                        k = (ocid, str(bid), str(tn["id"]))
                        add("ocds_bid_tenderer", k, k + (tn.get("name"),))
                for bi in bd.get("items") or []:
                    lot = item_lot.get(str(bi.get("id")))
                    if lot is not None:
                        k = (ocid, str(bid), str(lot))
                        add("ocds_bid_lot", k, k)
    return out


def main():
    """Full load. `--only-extension` (re)creates only the transaction and bid tables
    (the last four of TABLES)."""
    import psycopg2
    from psycopg2.extras import execute_values
    only_new = "--only-extension" in sys.argv
    out = extract()
    conn = psycopg2.connect(**DSN); cur = conn.cursor()
    tables = NEW_TABLES if only_new else TABLES
    for t in reversed(tables):
        cur.execute(f"DROP TABLE IF EXISTS {t} CASCADE")
    ddl = open(os.path.join(BASE, "mapping", "schema.sql"), encoding="utf-8").read()
    if only_new:
        ddl = ddl[ddl.index("-- @extension-tables"):]
    cur.execute(ddl)
    for t in tables:
        rows = out[t]
        if rows:
            execute_values(cur, f"INSERT INTO {t} VALUES %s", rows, page_size=5000)
        print(f"   {t:26s} {len(rows):>8,}")
    # Privacy: many suppliers are natural persons
    # and the data has no field that tells them apart, so no street address is
    # republished for any party.
    cur.execute("UPDATE ocds_party SET street_address = NULL")
    conn.commit()
    cur.execute("ANALYZE"); conn.commit()
    cur.close(); conn.close()
    print("[OK] done")


if __name__ == "__main__":
    main()
