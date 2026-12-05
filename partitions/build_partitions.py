# -*- coding: utf-8 -*-
"""Creates the partition schemas (views) in the dataset databases.

One PostgreSQL schema per partition, named p_<family>_<id>, containing a view
for every base table of the dataset: filtered where the table can be tied to
the partition key, a pass-through otherwise. The dataset's R2RML is reused
unchanged: the endpoint selects the schema through `currentSchema` in the
JDBC URL. Idempotent (CREATE OR REPLACE / DROP SCHEMA ... CASCADE).

Each family also has a remainder partition (``remainder`` in partitions.yaml):
everything whose key is not one of the ten partitions, NULL keys included, so
the eleven partitions together hold every row of the dataset exactly once.

Usage:  python build_partitions.py            # all families
        python build_partitions.py eea_industrial epa_aqs
        python build_partitions.py --drop     # remove all partition schemas
Connects to PostgreSQL on 127.0.0.1 (default port 55432, see PG below).
"""
import argparse
import os
import sys

import psycopg2
import yaml

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
HERE = os.path.dirname(os.path.abspath(__file__))
CFG = yaml.safe_load(open(os.path.join(HERE, "partitions.yaml"), encoding="utf-8"))
PG = dict(host="127.0.0.1", port=int(os.environ.get("RIDDLE_PGPORT", "55432")),
          user="riddle", password="riddle")


def schema_name(fam, part):
    return f"p_{fam}_{part['id']}"


def lit(v):
    return str(v).replace("'", "''")


class Key:
    """Which key values a partition holds: one value, or (remainder) none of the others."""

    def __init__(self, value=None, others=None, numeric=False):
        self.value, self.others, self.numeric = value, others, numeric

    def _v(self, v):
        return str(int(v)) if self.numeric else f"'{lit(v)}'"

    def where(self, col):
        if self.others is None:
            return f"{col} = {self._v(self.value)}"
        return f"({col} IS NULL OR {col} NOT IN ({', '.join(self._v(v) for v in self.others)}))"

    def in_list(self, col):
        """``col`` among the partition's values (for keys reached through a subquery)."""
        if self.others is None:
            return f"{col} = {self._v(self.value)}"
        return f"{col} IN ({', '.join(self._v(v) for v in self.others)})"


# Per-family view definitions. Each returns {table: SELECT ... WHERE ...} for
# the filtered tables; every other public table becomes a pass-through view.
def views_eea_industrial(k):
    fac = f"SELECT facility_inspire_id FROM public.eea_facility WHERE {k.where('country_code')}"
    inst = f"SELECT installation_inspire_id FROM public.eea_installation WHERE parent_facility_inspire_id IN ({fac})"
    if k.others is not None:
        # remainder = complement of the ten: rows that point to no installation or release of the ten
        # countries (rows whose installation or release is missing from the base tables included);
        # NOT EXISTS (anti-join) rather than NOT IN, which PostgreSQL cannot plan as one on these sizes
        ten = k.in_list("f.country_code")
        not_inst = lambda t: (  # noqa: E731
            f"SELECT * FROM public.{t} x WHERE NOT EXISTS (SELECT 1 FROM public.eea_installation i "
            f"JOIN public.eea_facility f ON f.facility_inspire_id = i.parent_facility_inspire_id "
            f"WHERE i.installation_inspire_id = x.installation_inspire_id AND {ten})")
        not_rel = (f"SELECT * FROM public.eea_release_method_classification x WHERE NOT EXISTS ("
                   f"SELECT 1 FROM public.eea_pollutant_release r JOIN public.eea_facility f "
                   f"ON f.facility_inspire_id = r.facility_inspire_id "
                   f"WHERE r.pollutant_release_id = x.pollutant_release_id AND {ten})")
    names = (f"SELECT DISTINCT r.country_name FROM public.eea_pollutant_release r "
             f"JOIN public.eea_facility f USING (facility_inspire_id) WHERE {k.in_list('f.country_code')}")
    # tables keyed by country name: the partition's names, or (remainder) every name not of the ten
    by_name = (lambda t: f"SELECT * FROM public.{t} WHERE country_name IN ({names})") if k.others is None else         (lambda t: f"SELECT * FROM public.{t} WHERE country_name IS NULL OR country_name NOT IN ({names})")
    v = {
        "eea_facility": f"SELECT * FROM public.eea_facility WHERE {k.where('country_code')}",
        "eea_site": f"SELECT * FROM public.eea_site WHERE {k.where('country_code')}",
        "eea_facility_function": f"SELECT * FROM public.eea_facility_function WHERE facility_inspire_id IN ({fac})",
        "eea_pollutant_release": f"SELECT * FROM public.eea_pollutant_release WHERE facility_inspire_id IN ({fac})",
        "eea_pollutant_transfer": f"SELECT * FROM public.eea_pollutant_transfer WHERE facility_inspire_id IN ({fac})",
        "eea_waste_transfer": f"SELECT * FROM public.eea_waste_transfer WHERE facility_inspire_id IN ({fac})",
        "eea_installation": f"SELECT * FROM public.eea_installation WHERE parent_facility_inspire_id IN ({fac})",
        "eea_competent_authority_inspection": f"SELECT * FROM public.eea_competent_authority_inspection WHERE installation_inspire_id IN ({inst})",
        "eea_waste_incineration_part": f"SELECT * FROM public.eea_waste_incineration_part WHERE parent_facility_inspire_id IN ({fac})",
        "eea_lcp_feature": by_name("eea_lcp_feature"),
        "eea_national_release": by_name("eea_national_release"),
        # release methods, facility details, ETS/ESPIRS identifiers, national tables
        "eea_release_method_classification": (
            f"SELECT * FROM public.eea_release_method_classification WHERE pollutant_release_id IN "
            f"(SELECT pollutant_release_id FROM public.eea_pollutant_release WHERE facility_inspire_id IN ({fac}))"),
        "eea_facility_detail": f"SELECT * FROM public.eea_facility_detail WHERE facility_inspire_id IN ({fac})",
        "eea_ets_identifier": f"SELECT * FROM public.eea_ets_identifier WHERE installation_inspire_id IN ({inst})",
        "eea_espirs_identifier": f"SELECT * FROM public.eea_espirs_identifier WHERE installation_inspire_id IN ({inst})",
        "eea_national_transfer": by_name("eea_national_transfer"),
        "eea_national_waste_transfer": by_name("eea_national_waste_transfer"),
        "eea_national_lcp": by_name("eea_national_lcp"),
    }
    if k.others is not None:
        for t in ("eea_competent_authority_inspection", "eea_ets_identifier", "eea_espirs_identifier"):
            v[t] = not_inst(t)
        v["eea_release_method_classification"] = not_rel
    return v


def views_epa_aqs(k):
    return {t: f"SELECT * FROM public.{t} WHERE {k.where('state_code')}"
            for t in ("aqs_site", "aqs_monitor", "aqs_hourly")}


def views_eia860(k):
    return {t: f"SELECT * FROM public.{t} WHERE {k.where('utility_id')}"
            for t in ("eia860_utility", "eia860_plant", "eia860_generator", "eia860_owner",
                      "eia860_wind", "eia860_solar", "eia860_storage", "eia860_enviro_equip",
                      # all carry utility_id
                      "eia860_multifuel", "eia860_boiler_generator", "eia860_boiler_cooling",
                      "eia860_boiler_pm", "eia860_boiler_so2", "eia860_boiler_nox",
                      "eia860_boiler_mercury", "eia860_boiler_stack_flue",
                      "eia860_emission_control_equipment", "eia860_cooling", "eia860_fgp",
                      "eia860_fgd", "eia860_stack_flue")}


def views_ted(k):
    # buyer = organisation ORG-0001 of the notice (buyer_org_id is empty in the source)
    notices = (f"SELECT notice_id FROM public.ted_organisation "
               f"WHERE org_local_id = 'ORG-0001' AND {k.in_list('country_code')}")
    cond = f"notice_id IN ({notices})" if k.others is None else f"notice_id NOT IN ({notices})"
    return {t: f"SELECT * FROM public.{t} WHERE {cond}"
            for t in ("ted_notice", "ted_organisation", "ted_lot", "ted_lot_cpv",
                      "ted_lot_result", "ted_tender",
                      # buyers, tendering parties and settled contracts; all notice-scoped
                      "ted_notice_buyer", "ted_lot_result_tender", "ted_tendering_party",
                      "ted_contract", "ted_contract_tender", "ted_lot_result_contract")}


def views_gleif_l1(k):
    leis = f"SELECT lei FROM public.lei_entity WHERE {k.where('reg_managing_lou')}"
    v = {"lei_entity": f"SELECT * FROM public.lei_entity WHERE {k.where('reg_managing_lou')}"}
    for t in ("lei_address", "lei_other_name", "lei_event", "lei_event_field",
              "lei_successor", "lei_other_validation_authority"):
        v[t] = f"SELECT * FROM public.{t} WHERE lei IN ({leis})"
    v["rr_relationship"] = f"SELECT * FROM public.rr_relationship WHERE start_node IN ({leis})"
    for t in ("rr_period", "rr_qualifier", "rr_quantifier"):
        v[t] = f"SELECT * FROM public.{t} WHERE rr_id IN (SELECT rr_id FROM public.rr_relationship WHERE start_node IN ({leis}))"
    v["repex_exception"] = f"SELECT * FROM public.repex_exception WHERE lei IN ({leis})"
    v["repex_reason"] = f"SELECT * FROM public.repex_reason WHERE lei IN ({leis})"
    return v


BUILDERS = {"eea_industrial": views_eea_industrial, "epa_aqs": views_epa_aqs,
            "eia860": views_eia860, "ted": views_ted, "gleif_l1": views_gleif_l1}


# Code lists that are read by triples maps of their own: served by the remainder endpoint only, empty in the
# ten partitions of a reporting organisation. Otherwise the federation returns each of their rows once per
# partition and a federated sum over a join with them is multiplied.
# A table that is joined inside another triples map's logical table must not be listed here.
REFERENCE_TABLES = {
    "eea_industrial": ["eea_pollutant_cas"],
    "epa_aqs": ["aqs_parameter", "aqs_param_eionet"],
}


def public_tables(cur):
    cur.execute("SELECT table_name FROM information_schema.tables "
                "WHERE table_schema='public' AND table_type='BASE TABLE' ORDER BY 1")
    return [r[0] for r in cur.fetchall()]


def columns(cur, table):
    cur.execute("SELECT column_name FROM information_schema.columns "
                "WHERE table_schema='public' AND table_name=%s", (table,))
    return {r[0] for r in cur.fetchall()}


NUMERIC_KEY = {"eia860"}


def partitions_of(f, fam):
    """The ten partitions with their keys, then the remainder (None of their keys)."""
    numeric = fam in NUMERIC_KEY
    out = [(p, Key(p["key"], numeric=numeric)) for p in f["partitions"]]
    if f.get("remainder"):
        out.append((f["remainder"], Key(others=[p["key"] for p in f["partitions"]], numeric=numeric)))
    return out


def build(fam, drop=False, only=None):
    f = CFG["families"][fam]
    conn = psycopg2.connect(dbname=f["db"], **PG)
    conn.autocommit = True
    cur = conn.cursor()
    tables = public_tables(cur)
    for part, key in partitions_of(f, fam):
        if only and part["id"] not in only:
            continue
        sch = schema_name(fam, part)
        cur.execute(f'DROP SCHEMA IF EXISTS "{sch}" CASCADE')
        if drop:
            print(f"[--] dropped {sch}")
            continue
        cur.execute(f'CREATE SCHEMA "{sch}"')
        filtered = BUILDERS[fam](key)
        for t in tables:
            sql = filtered.get(t, f"SELECT * FROM public.{t}")
            if t in REFERENCE_TABLES.get(fam, ()) and part is not f.get("remainder"):
                sql = f"SELECT * FROM public.{t} WHERE false"
            cur.execute(f'CREATE VIEW "{sch}"."{t}" AS {sql}')
        cur.execute(f'SELECT count(*) FROM "{sch}"."{f["main_table"]}"')
        n = cur.fetchone()[0]
        part["rows_main"] = int(n)
        print(f"[OK] {sch:28s} {f['main_table']:22s} {n:>9,} rows  ({len(filtered)} filtered, {len(tables)-len(filtered)} pass-through)")
    conn.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("families", nargs="*")
    ap.add_argument("--drop", action="store_true")
    ap.add_argument("--only", nargs="*", help="partition ids to (re)build, e.g. --only other")
    a = ap.parse_args()
    fams = a.families or list(CFG["families"])
    for fam in fams:
        print(f"== {fam} ==")
        build(fam, drop=a.drop, only=set(a.only) if a.only else None)
    if not a.drop:
        path = os.path.join(HERE, "partitions.yaml.counts")
        if a.only and os.path.exists(path):  # keep the counts of the partitions not rebuilt now
            old = yaml.safe_load(open(path, encoding="utf-8"))
            for fam, f in CFG["families"].items():
                prev = old["families"].get(fam, {})
                rows = {p["id"]: p.get("rows_main") for p in prev.get("partitions", [])}
                if prev.get("remainder"):
                    rows[prev["remainder"]["id"]] = prev["remainder"].get("rows_main")
                for p in f["partitions"] + ([f["remainder"]] if f.get("remainder") else []):
                    p.setdefault("rows_main", rows.get(p["id"]))
        yaml.safe_dump(CFG, open(path, "w", encoding="utf-8"), allow_unicode=True, sort_keys=False)
        print("counts written to partitions.yaml.counts")


if __name__ == "__main__":
    main()
