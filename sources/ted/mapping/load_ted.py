# -*- coding: utf-8 -*-
"""Extracts the TED core entities from eForms XML into Postgres.

Extraction rules (see ../MODELING.md, "Loader"):
  * Tenders: only the direct children efac:NoticeResult/efac:LotTender are
    tenders; efac:LotResult and efac:SettledContract repeat the tender id as a
    bare reference.
  * Tenderers: efac:LotTender names a tendering party (TPA-xxxx); its
    organisations are listed under efac:NoticeResult/efac:TenderingParty/
    efac:Tenderer and go into ted_tendering_party.
  * Lot results: number of received tenders (statistics code `tenders`),
    highest and lowest admissible tender value, and the winning tenders as a
    link table. award_value / award_currency stay NULL.
  * Buyers: ted_notice.buyer_org_id is the first cac:ContractingParty; all of
    them go into ted_notice_buyer.
  * Notice columns: procedure identifier (cbc:ContractFolderID), procedure
    type, procedure title, notice-level total value.
  * Settled contracts: efac:NoticeResult/efac:SettledContract (contract id,
    contract number BT-150, title BT-721, conclusion date BT-145, winner decision
    date BT-1451) into ted_contract; the tenders a contract includes (BT-3202)
    into ted_contract_tender; the lot results that name a contract
    (efac:LotResult/efac:SettledContract/cbc:ID) into ted_lot_result_contract.
  * Not loaded: cac:TenderResult/cbc:AwardDate at notice level. UBL requires the
    element, eForms does not use it; 801 of 973 award notices carry 2000-01-01,
    13 carry 1970-01-01. The award date of a contract is BT-1451 above.
  * `--only t1,t2` (re)creates and loads only the named tables, without dropping
    the others (the partition schemas hold views on them).
"""
import tarfile, sys, os, re
import xml.etree.ElementTree as ET

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
TAR = os.path.join(BASE, "data", "daily_202600001.tar.gz")
DSN = dict(host="127.0.0.1", port=55432, dbname="ted", user="riddle", password="riddle")

NS = {
    "cbc": "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2",
    "cac": "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2",
    "efac": "http://data.europa.eu/p27/eforms-ubl-extension-aggregate-components/1",
    "efbc": "http://data.europa.eu/p27/eforms-ubl-extension-basic-components/1",
    "ext": "urn:oasis:names:specification:ubl:schema:xsd:CommonExtensionComponents-2",
}
NR = "ext:UBLExtensions/ext:UBLExtension/ext:ExtensionContent/*/efac:NoticeResult"


def txt(el, path, default=None):
    if el is None:
        return default
    n = el.find(path, NS)
    return n.text.strip() if n is not None and n.text else default


def attr(el, path, name):
    if el is None:
        return None
    n = el.find(path, NS)
    return n.get(name) if n is not None else None


def date(v):
    if not v:
        return None
    m = re.match(r"(\d{4}-\d{2}-\d{2})", str(v))
    return m.group(1) if m else None


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def extract(tar_path=TAR):
    """Returns a dict table -> list of row tuples (column order as in schema.sql)."""
    out = {k: [] for k in ["ted_notice", "ted_notice_buyer", "ted_organisation", "ted_lot",
                           "ted_lot_cpv", "ted_lot_result", "ted_lot_result_tender",
                           "ted_tender", "ted_tendering_party", "ted_contract",
                           "ted_contract_tender", "ted_lot_result_contract"]}
    seen = {k: set() for k in out}
    bad = 0
    tf = tarfile.open(tar_path)
    members = [m for m in tf.getmembers() if m.isfile() and m.name.endswith(".xml")]
    for m in members:
        try:
            root = ET.parse(tf.extractfile(m)).getroot()
        except ET.ParseError:
            bad += 1
            continue
        ntype = root.tag.split("}")[-1]
        nid = txt(root, "cbc:ID") or os.path.basename(m.name)
        nres = root.find(NR, NS)

        # Buyers (cac:ContractingParty, may be several: joint procurement)
        buyers = []
        for cp in root.findall("cac:ContractingParty", NS):
            bid = txt(cp, "cac:Party/cac:PartyIdentification/cbc:ID")
            if bid and (nid, bid) not in seen["ted_notice_buyer"]:
                seen["ted_notice_buyer"].add((nid, bid))
                buyers.append(bid)
                out["ted_notice_buyer"].append((nid, bid, len(buyers)))

        # Notice
        out["ted_notice"].append((
            nid, ntype, txt(root, "cbc:UBLVersionID"), date(txt(root, "cbc:IssueDate")),
            txt(root, "cbc:NoticeLanguageCode"),
            txt(root, "cbc:RegulatoryDomain") or txt(root, ".//cbc:ID[@schemeName='LegalBasis']"),
            attr(root, "cbc:NoticeTypeCode", "listName"),
            txt(root, "cbc:NoticeTypeCode"),
            buyers[0] if buyers else None, os.path.basename(m.name),
            txt(root, "cbc:ContractFolderID"),
            txt(root, "cac:TenderingProcess/cbc:ProcedureCode"),
            txt(root, "cac:ProcurementProject/cbc:Name"),
            num(txt(nres, "cbc:TotalAmount")),
            attr(nres, "cbc:TotalAmount", "currencyID")))

        # Organisations (efac:Organization in the extension)
        for o in root.findall(".//efac:Organization", NS):
            comp = o.find("efac:Company", NS)
            if comp is None:
                continue
            oid = txt(comp, "cac:PartyIdentification/cbc:ID")
            if not oid or (nid, oid) in seen["ted_organisation"]:
                continue
            seen["ted_organisation"].add((nid, oid))
            addr = comp.find("cac:PostalAddress", NS)
            out["ted_organisation"].append((
                nid, oid,
                txt(comp, "cac:PartyName/cbc:Name"),
                txt(comp, "cac:PartyLegalEntity/cbc:CompanyID"),
                attr(comp, "cac:PartyLegalEntity/cbc:CompanyID", "schemeName"),
                txt(addr, "cac:Country/cbc:IdentificationCode"),
                txt(addr, "cbc:CityName"),
                txt(addr, "cbc:PostalZone"),
                txt(addr, "cbc:CountrySubentityCode"),
                txt(addr, "cbc:StreetName"),
                txt(comp, "efbc:CompanySizeCode")))

        # Lots
        for lot in root.findall("cac:ProcurementProjectLot", NS):
            lid = txt(lot, "cbc:ID")
            if not lid or (nid, lid) in seen["ted_lot"]:
                continue
            seen["ted_lot"].add((nid, lid))
            pp = lot.find("cac:ProcurementProject", NS)
            loc = pp.find("cac:RealizedLocation", NS) if pp is not None else None
            per = pp.find("cac:PlannedPeriod", NS) if pp is not None else None
            main = txt(pp, "cac:MainCommodityClassification/cbc:ItemClassificationCode")
            out["ted_lot"].append((
                nid, lid,
                txt(pp, "cbc:Name"),
                txt(pp, "cbc:Description"),
                txt(pp, "cbc:ProcurementTypeCode"),
                main,
                txt(loc, "cac:Address/cbc:CountrySubentityCode"),
                txt(loc, "cac:Address/cac:Country/cbc:IdentificationCode"),
                num(txt(pp, "cac:RequestedTenderTotal/cbc:EstimatedOverallContractAmount")),
                attr(pp, "cac:RequestedTenderTotal/cbc:EstimatedOverallContractAmount",
                     "currencyID"),
                date(txt(per, "cbc:StartDate")),
                date(txt(per, "cbc:EndDate"))))
            if pp is not None:
                if main and (nid, lid, main) not in seen["ted_lot_cpv"]:
                    seen["ted_lot_cpv"].add((nid, lid, main))
                    out["ted_lot_cpv"].append((nid, lid, main, True))
                for ac in pp.findall("cac:AdditionalCommodityClassification/"
                                     "cbc:ItemClassificationCode", NS):
                    if ac.text and (nid, lid, ac.text.strip()) not in seen["ted_lot_cpv"]:
                        seen["ted_lot_cpv"].add((nid, lid, ac.text.strip()))
                        out["ted_lot_cpv"].append((nid, lid, ac.text.strip(), False))

        if nres is None:
            continue

        # Award results (direct children of efac:NoticeResult only)
        for lr in nres.findall("efac:LotResult", NS):
            rid = txt(lr, "cbc:ID")
            if not rid or (nid, rid) in seen["ted_lot_result"]:
                continue
            seen["ted_lot_result"].add((nid, rid))
            ntend = None
            for st in lr.findall("efac:ReceivedSubmissionsStatistics", NS):
                if txt(st, "efbc:StatisticsCode") == "tenders":
                    v = num(txt(st, "efbc:StatisticsNumeric"))
                    ntend = int(v) if v is not None else None
            out["ted_lot_result"].append((
                nid, rid, txt(lr, "efac:TenderLot/cbc:ID"),
                None, None,                        # award_value/award_currency: always NULL
                ntend, txt(lr, "cbc:TenderResultCode"),
                num(txt(lr, "cbc:HigherTenderAmount")),
                num(txt(lr, "cbc:LowerTenderAmount")),
                attr(lr, "cbc:HigherTenderAmount", "currencyID")
                or attr(lr, "cbc:LowerTenderAmount", "currencyID")))
            for t in lr.findall("efac:LotTender/cbc:ID", NS):
                k = (nid, rid, t.text.strip())
                if t.text and k not in seen["ted_lot_result_tender"]:
                    seen["ted_lot_result_tender"].add(k)
                    out["ted_lot_result_tender"].append(k)
            for c in lr.findall("efac:SettledContract/cbc:ID", NS):
                k = (nid, rid, c.text.strip() if c.text else None)
                if k[2] and k not in seen["ted_lot_result_contract"]:
                    seen["ted_lot_result_contract"].add(k)
                    out["ted_lot_result_contract"].append(k)

        # Settled contracts (direct children of efac:NoticeResult only)
        lang = txt(root, "cbc:NoticeLanguageCode")
        for sc in nres.findall("efac:SettledContract", NS):
            cid = txt(sc, "cbc:ID")
            if not cid or (nid, cid) in seen["ted_contract"]:
                continue
            seen["ted_contract"].add((nid, cid))
            titles = [t for t in sc.findall("cbc:Title", NS) if t.text and t.text.strip()]
            title = next((t for t in titles if t.get("languageID") == lang),
                         titles[0] if titles else None)
            out["ted_contract"].append((
                nid, cid,
                txt(sc, "efac:ContractReference/cbc:ID"),
                title.text.strip() if title is not None else None,
                date(txt(sc, "cbc:IssueDate")),
                date(txt(sc, "cbc:AwardDate"))))
            for t in sc.findall("efac:LotTender/cbc:ID", NS):
                k = (nid, cid, t.text.strip() if t.text else None)
                if k[2] and k not in seen["ted_contract_tender"]:
                    seen["ted_contract_tender"].add(k)
                    out["ted_contract_tender"].append(k)

        # Tendering parties -> organisations
        for tp in nres.findall("efac:TenderingParty", NS):
            tpid = txt(tp, "cbc:ID")
            if not tpid:
                continue
            for te in tp.findall("efac:Tenderer", NS):
                oid = txt(te, "cbc:ID")
                k = (nid, tpid, oid)
                if oid and k not in seen["ted_tendering_party"]:
                    seen["ted_tendering_party"].add(k)
                    gl = txt(te, "efbc:GroupLeadIndicator")
                    out["ted_tendering_party"].append(
                        (nid, tpid, oid, None if gl is None else gl == "true"))
        members_of = {}
        for (n_, tpid, oid, gl) in [r for r in out["ted_tendering_party"] if r[0] == nid]:
            members_of.setdefault(tpid, []).append((not gl, oid))   # group lead first

        # Tenders (direct children of efac:NoticeResult only)
        for lt in nres.findall("efac:LotTender", NS):
            tid = txt(lt, "cbc:ID")
            if not tid or (nid, tid) in seen["ted_tender"]:
                continue
            seen["ted_tender"].add((nid, tid))
            tpid = txt(lt, "efac:TenderingParty/cbc:ID")
            mem = sorted(members_of.get(tpid, []))
            out["ted_tender"].append((
                nid, tid, txt(lt, "efac:TenderLot/cbc:ID"),
                num(txt(lt, "cac:LegalMonetaryTotal/cbc:PayableAmount")),
                attr(lt, "cac:LegalMonetaryTotal/cbc:PayableAmount", "currencyID"),
                mem[0][1] if mem else None,
                tpid,
                txt(lt, "cbc:RankCode")))
    tf.close()
    return out, len(members), bad


INSERT_ORDER = ["ted_notice", "ted_notice_buyer", "ted_organisation", "ted_lot", "ted_lot_cpv",
                "ted_lot_result", "ted_lot_result_tender", "ted_tender", "ted_tendering_party",
                "ted_contract", "ted_contract_tender", "ted_lot_result_contract"]


def schema_statements(tables):
    """CREATE TABLE / CREATE INDEX statements of schema.sql for the given tables."""
    sql = open(os.path.join(BASE, "mapping", "schema.sql"), encoding="utf-8").read()
    sql = "\n".join(re.sub(r"--.*$", "", l) for l in sql.splitlines())
    stmts = [x.strip() for x in sql.split(";") if x.strip()]
    pick = []
    for st in stmts:
        m = re.match(r"CREATE (?:TABLE|INDEX \w+ ON) (\w+)", st)
        if m and m.group(1) in tables:
            pick.append(st)
    return pick


def main():
    import argparse
    import psycopg2
    from psycopg2.extras import execute_batch
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", help="comma-separated tables to (re)load; the others stay untouched")
    a = ap.parse_args()
    out, n, bad = extract()
    print(f"{n} notices in the package")
    conn = psycopg2.connect(**DSN); cur = conn.cursor()
    if a.only:
        tables = [t for t in INSERT_ORDER if t in a.only.split(",")]
        for t in reversed(tables):
            cur.execute(f"DROP TABLE IF EXISTS {t}")
        for st in schema_statements(tables):
            cur.execute(st)
    else:
        tables = INSERT_ORDER
        for t in reversed(INSERT_ORDER):
            cur.execute(f"DROP TABLE IF EXISTS {t} CASCADE")
        # ted_legal_basis_celex is built separately (data/build_legal_basis_crosswalk.py)
        cur.execute("DROP TABLE IF EXISTS ted_legal_basis_celex CASCADE")
        cur.execute(open(os.path.join(BASE, "mapping", "schema.sql"), encoding="utf-8").read())
    for t in tables:
        rows = out[t]
        if rows:
            execute_batch(cur, f"INSERT INTO {t} VALUES ({','.join(['%s'] * len(rows[0]))})",
                          rows, 1000)
        print(f"   {t:24s} {len(rows):>7,}")
    conn.commit()
    if bad:
        print(f"     ({bad} XML parse errors skipped)")
    if not a.only:
        print("[!] reload ted_legal_basis_celex from data/legal_basis_crosswalk.csv")
    cur.execute("ANALYZE"); conn.commit()
    cur.close(); conn.close()


if __name__ == "__main__":
    main()
