# -*- coding: utf-8 -*-
"""Verifies the BatteryPass-12K VKG via SPARQL against the SQL truth.

Usage:  python verify_sparql.py [--endpoint URL] [--pgport N]
Default endpoint: http://127.0.0.1:18115/sparql (an Ontop endpoint serving
endpoints/batterypass12k against the PostgreSQL database).
"""
import argparse
import sys

import psycopg2
import requests

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ap = argparse.ArgumentParser()
ap.add_argument("--endpoint", default="http://127.0.0.1:18115/sparql")
ap.add_argument("--pgport", type=int, default=55432)
a = ap.parse_args()

EP = a.endpoint
PG = dict(host="127.0.0.1", port=a.pgport, dbname="batterypass12k",
          user="riddle", password="riddle")

PFX = """
PREFIX gbp:  <https://www.globalbattery.org/ontology/battery-passport#>
PREFIX cx:   <https://catenax.example.org/ontology/ext#>
PREFIX org:  <http://www.w3.org/ns/org#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX xsd:  <http://www.w3.org/2001/XMLSchema#>
"""


def sparql(q):
    r = requests.post(EP, data={"query": PFX + q},
                      headers={"Accept": "application/sparql-results+json"},
                      timeout=900)
    r.raise_for_status()
    return r.json()["results"]["bindings"]


def sql(q):
    c = psycopg2.connect(**PG)
    cur = c.cursor()
    cur.execute(q)
    v = cur.fetchall()
    cur.close()
    c.close()
    return v


def check(label, sq, qq):
    sp = sparql(sq)
    n_sp = int(sp[0]["c"]["value"]) if sp and "c" in sp[0] else len(sp)
    n_sql = sql(qq)[0][0]
    ok = n_sp == n_sql
    print(f"[{'OK ' if ok else 'MISMATCH'}] {label:60s} SPARQL={n_sp:8d}  SQL={n_sql:8d}")
    return ok


print("=" * 96)
print("BatteryPass-12K — STRUCTURAL VERIFICATION  (SPARQL via Ontop vs. SQL truth)")
print("=" * 96)
ok = True

# core entities
ok &= check("Passports",
            "SELECT (COUNT(DISTINCT ?p) AS ?c) WHERE { ?p a gbp:BatteryPassport }",
            "SELECT COUNT(*) FROM bp_passport")
ok &= check("Batteries",
            "SELECT (COUNT(DISTINCT ?b) AS ?c) WHERE { ?b a gbp:Battery }",
            "SELECT COUNT(*) FROM bp_passport")
ok &= check("  ... also typed cx:Part (alignment to catena_x)",
            "SELECT (COUNT(DISTINCT ?b) AS ?c) WHERE { ?b a cx:Part }",
            "SELECT COUNT(*) FROM bp_passport")
ok &= check("  individually serialised = cx:SerialPart",
            "SELECT (COUNT(DISTINCT ?b) AS ?c) WHERE { ?b a cx:SerialPart }",
            "SELECT COUNT(*) FROM bp_passport WHERE material_flow_aggregation='individual battery'")
ok &= check("  batch passports = cx:Batch",
            "SELECT (COUNT(DISTINCT ?b) AS ?c) WHERE { ?b a cx:Batch }",
            "SELECT COUNT(*) FROM bp_passport WHERE material_flow_aggregation='batch of batteries'")
ok &= check("Passport -> battery links",
            "SELECT (COUNT(*) AS ?c) WHERE { ?p gbp:describesBattery ?b }",
            "SELECT COUNT(*) FROM bp_passport")
ok &= check("Pilots",
            "SELECT (COUNT(DISTINCT ?x) AS ?c) WHERE { ?x a gbp:Pilot }",
            "SELECT COUNT(*) FROM bp_pilot")
ok &= check("Organisations (also org:Organization)",
            "SELECT (COUNT(DISTINCT ?o) AS ?c) WHERE { ?o a org:Organization }",
            "SELECT COUNT(*) FROM bp_organisation")

# conformance label
print("-" * 96)
ok &= check("Conformant passports",
            "SELECT (COUNT(*) AS ?c) WHERE { ?p gbp:isConformant true }",
            "SELECT COUNT(*) FROM bp_passport WHERE is_conformant")
ok &= check("Injected inconsistency statements",
            "SELECT (COUNT(*) AS ?c) WHERE { ?p gbp:inconsistencyType ?t }",
            "SELECT COUNT(*) FROM bp_inconsistency")
ok &= check("Passports with an invalid chemistry code",
            "SELECT (COUNT(*) AS ?c) WHERE { ?b gbp:chemistry ?ch . FILTER(?ch NOT IN ('LFP','NCM')) }",
            "SELECT COUNT(*) FROM bp_passport WHERE battery_chemistry NOT IN ('LFP','NCM')")

# producers, countries, assurance
print("-" * 96)
ok &= check("Battery producer links",
            "SELECT (COUNT(*) AS ?c) WHERE { ?b gbp:batteryProducer ?o }",
            "SELECT COUNT(*) FROM bp_passport WHERE battery_producer IS NOT NULL")
ok &= check("EV manufacturer links (excl. 'not applicable')",
            "SELECT (COUNT(*) AS ?c) WHERE { ?b gbp:evManufacturer ?o }",
            "SELECT COUNT(*) FROM bp_passport p JOIN bp_organisation o ON o.org_name=p.ev_oem")
ok &= check("Battery produced-in country links (EU vocabulary IRIs)",
            "SELECT (COUNT(*) AS ?c) WHERE { ?b gbp:producedIn ?cty }",
            "SELECT COUNT(*) FROM bp_passport p JOIN bp_country c ON c.country_name=p.country_of_battery_production")
ok &= check("  ... all pointing at CHN",
            "SELECT (COUNT(*) AS ?c) WHERE { ?b gbp:producedIn <http://publications.europa.eu/resource/authority/country/CHN> }",
            "SELECT COUNT(*) FROM bp_passport WHERE country_of_battery_production='China'")
ok &= check("Vehicle produced-in links (absent for 'not applicable')",
            "SELECT (COUNT(*) AS ?c) WHERE { ?b gbp:vehicleProducedIn ?cty }",
            "SELECT COUNT(*) FROM bp_passport p JOIN bp_country c ON c.country_name=p.country_of_ev_production")
ok &= check("Data collection assured-by links",
            "SELECT (COUNT(*) AS ?c) WHERE { ?p gbp:dataCollectionAssuredBy ?o }",
            "SELECT COUNT(*) FROM bp_assurance a JOIN bp_organisation o ON o.org_name=a.org_name WHERE assurance_role='data_collection'")
ok &= check("Data verification assured-by links (excl. 'not applicable')",
            "SELECT (COUNT(*) AS ?c) WHERE { ?p gbp:dataVerificationAssuredBy ?o }",
            "SELECT COUNT(*) FROM bp_assurance a JOIN bp_organisation o ON o.org_name=a.org_name WHERE assurance_role='data_verification'")
ok &= check("Pilot partner links",
            "SELECT (COUNT(*) AS ?c) WHERE { ?x gbp:hasPartner ?o }",
            "SELECT COUNT(*) FROM bp_pilot_partner pp JOIN bp_organisation o ON o.org_name=pp.partner_name")

# materials
print("-" * 96)
ok &= check("Traced materials (excl. 'not applicable')",
            "SELECT (COUNT(DISTINCT ?m) AS ?c) WHERE { ?m a gbp:TracedMaterial }",
            "SELECT COUNT(*) FROM bp_traced_material WHERE material_name IS NOT NULL AND material_name<>'not applicable'")
ok &= check("Passport -> traced material links",
            "SELECT (COUNT(*) AS ?c) WHERE { ?p gbp:tracedMaterial ?m }",
            "SELECT COUNT(*) FROM bp_traced_material WHERE material_name IS NOT NULL AND material_name<>'not applicable'")
ok &= check("Traced materials with a physical mass (typed)",
            "SELECT (COUNT(*) AS ?c) WHERE { ?m a gbp:TracedMaterial ; gbp:physicalAmountKg ?kg }",
            "SELECT COUNT(*) FROM bp_traced_material WHERE material_name<>'not applicable' AND physical_amount_kg IS NOT NULL")
ok &= check("Traced materials with origin country link",
            "SELECT (COUNT(*) AS ?c) WHERE { ?m a gbp:TracedMaterial ; gbp:originCountry ?cty }",
            "SELECT COUNT(*) FROM bp_traced_material m JOIN bp_country c ON c.country_name=m.origin_country WHERE material_name<>'not applicable'")
ok &= check("Supplier shares (of materialised materials)",
            "SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE { ?s a gbp:SupplierShare }",
            "SELECT COUNT(*) FROM bp_material_share s JOIN bp_traced_material m USING (serial_number, material_rank) WHERE m.material_name<>'not applicable'")
ok &= check("Material -> supplier share links",
            "SELECT (COUNT(*) AS ?c) WHERE { ?m gbp:supplierShare ?s }",
            "SELECT COUNT(*) FROM bp_material_share s JOIN bp_traced_material m USING (serial_number, material_rank) WHERE m.material_name<>'not applicable'")
ok &= check("Disclaimers",
            "SELECT (COUNT(*) AS ?c) WHERE { ?p gbp:disclaimer ?t }",
            "SELECT COUNT(*) FROM bp_comment")

# data-quality signatures relevant for questions
print("-" * 96)
ok &= check("Materials whose traced mass exceeds the physical mass",
            "SELECT (COUNT(*) AS ?c) WHERE { ?m gbp:physicalAmountKg ?p ; gbp:tracedAmountKg ?t . FILTER(?t > ?p) }",
            "SELECT COUNT(*) FROM bp_traced_material WHERE material_name<>'not applicable' AND traced_amount_kg > physical_amount_kg")
ok &= check("Passports whose tracing period ends before it starts",
            "SELECT (COUNT(*) AS ?c) WHERE { ?p gbp:tracingPeriodStart ?s ; gbp:tracingPeriodEnd ?e . FILTER(?e < ?s) }",
            "SELECT COUNT(*) FROM bp_passport WHERE tracing_period_end < tracing_period_start")
ok &= check("Batteries with a lifetime stated WITH the unit 'cycles'",
            "SELECT (COUNT(*) AS ?c) WHERE { ?b gbp:expectedLifetimeRaw ?r . FILTER(CONTAINS(?r, 'cycles')) }",
            "SELECT COUNT(*) FROM bp_passport WHERE expected_lifetime_raw LIKE '%cycles%'")
ok &= check("Batteries with non-positive mass (injected 'unrealistic_data')",
            "SELECT (COUNT(*) AS ?c) WHERE { ?b gbp:weightKg ?w . FILTER(?w <= 0) }",
            "SELECT COUNT(*) FROM bp_passport WHERE weight_kg <= 0")

# comments per passport section
ok &= check("Comments (gbp:disclaimer, via subproperties)",
            "SELECT (COUNT(*) AS ?c) WHERE { ?p gbp:disclaimer ?d }",
            "SELECT COUNT(*) FROM bp_comment")
ok &= check("  of which in the battery information section",
            "SELECT (COUNT(*) AS ?c) WHERE { ?p gbp:batteryInformationDisclaimer ?d }",
            "SELECT COUNT(*) FROM bp_comment WHERE section = 'battery_information'")
ok &= check("  of which in the bill of materials section",
            "SELECT (COUNT(*) AS ?c) WHERE { ?p gbp:billOfMaterialsDisclaimer ?d }",
            "SELECT COUNT(*) FROM bp_comment WHERE section = 'bill_of_materials'")

print("=" * 96)
print("RESULT:", "ALL CHECKS PASSED" if ok else "MISMATCHES — see above")
sys.exit(0 if ok else 1)
