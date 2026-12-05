# -*- coding: utf-8 -*-
"""Extract the objects that the USLCI export references but does not contain.

The USLCI repository release v1.2026-06.0 depends on the openLCA library
`U.S._electricity_baseline_v1.2026-06.0` (named in `openlca.json` of the export).
Objects that belong to that library are referenced by the repository's processes
and flows but are not part of the repository export. This script reads the
library file (an openLCA library: matrices plus `meta.zip`, the JSON-LD records
of its objects) and copies exactly the referenced closure into
`data/elci_library_objects.json`, verbatim, together with provenance.

Selection (iterated until nothing new is added):
  * flows referenced by exchanges or allocation factors and absent from flows/
  * processes referenced as defaultProvider and absent from processes/
    (taken as published in the library metadata: description, documentation and
    their reference exchange; the library holds the remaining inventory only as
    matrices)
  * locations of processes, actors (data generator, documentor) and sources
    (publication, sources) of the library processes
  * flow properties referenced by flow property factors or exchanges and present
    neither as a file nor embedded in an exchange, and the unit groups of every
    loaded flow property that are absent from unit_groups/

Standard library only; run it on the downloaded library with `python -I`:

    python -I extract_library_objects.py <library.zip> [retrieved-date]
"""
import datetime
import hashlib
import io
import json
import os
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
DS = os.path.normpath(os.path.join(HERE, ".."))
USLCI_ZIP = os.path.join(DS, "data", "uslci_jsonld.zip")
OUT = os.path.join(DS, "data", "elci_library_objects.json")

lib_path = sys.argv[1]
retrieved = sys.argv[2] if len(sys.argv) > 2 else datetime.date.today().isoformat()


def sha256(b):
    return hashlib.sha256(b).hexdigest()


def ids_of(z, folder):
    return {n.split("/")[1][:-5] for n in z.namelist()
            if n.startswith(folder + "/") and n.count("/") == 1 and n.endswith(".json")}


def rid(d, key):
    v = d.get(key) if isinstance(d, dict) else None
    return v.get("@id") if isinstance(v, dict) else None


uz = zipfile.ZipFile(USLCI_ZIP)
olca = json.loads(uz.read("openlca.json"))
lib_ids = [x["id"] for x in olca.get("libraries", [])]
lib_raw = open(lib_path, "rb").read()
lz = zipfile.ZipFile(io.BytesIO(lib_raw))
lib_meta = json.loads(lz.read("library.json"))
assert lib_meta["name"] in lib_ids, f"{lib_meta['name']} is not a dependency of the export"
meta_raw = lz.read("meta.zip")
mz = zipfile.ZipFile(io.BytesIO(meta_raw))

U = {f: ids_of(uz, f) for f in ["flows", "processes", "locations", "actors", "sources",
                                "flow_properties", "unit_groups"]}
L = {f: ids_of(mz, f) for f in ["flows", "processes", "locations", "actors", "sources",
                                "flow_properties", "unit_groups"]}


def uget(folder, i):
    return json.loads(uz.read(f"{folder}/{i}.json"))


def lget(folder, i):
    return json.loads(mz.read(f"{folder}/{i}.json"))


# References made by the export itself
ref = {k: set() for k in U}
embedded_fp = set()
for i in U["processes"]:
    p = uget("processes", i)
    if rid(p, "location"):
        ref["locations"].add(rid(p, "location"))
    for e in p.get("exchanges") or []:
        if rid(e, "flow"):
            ref["flows"].add(rid(e, "flow"))
        if rid(e, "defaultProvider"):
            ref["processes"].add(rid(e, "defaultProvider"))
        if rid(e, "flowProperty"):
            embedded_fp.add(rid(e, "flowProperty"))
    for a in p.get("allocationFactors") or []:
        if rid(a, "product"):
            ref["flows"].add(rid(a, "product"))
for i in U["flows"]:
    for fp in uget("flows", i).get("flowProperties") or []:
        ref["flow_properties"].add(rid(fp, "flowProperty"))
for i in U["flow_properties"]:
    if rid(uget("flow_properties", i), "unitGroup"):
        ref["unit_groups"].add(rid(uget("flow_properties", i), "unitGroup"))

sel = {k: set() for k in U}
not_found = {k: set() for k in U}


def want(folder, i):
    if not i or i in U[folder] or i in sel[folder]:
        return False
    if folder == "flow_properties" and i in embedded_fp:
        return False          # present as an embedded record in the export
    if i not in L[folder]:
        not_found[folder].add(i)
        return False
    sel[folder].add(i)
    return True


for folder, ids in ref.items():
    for i in ids:
        want(folder, i)

changed = True
while changed:
    changed = False
    for i in list(sel["processes"]):
        p = lget("processes", i)
        changed |= want("locations", rid(p, "location"))
        d = p.get("processDocumentation") or {}
        for k in ("dataGenerator", "dataDocumentor"):
            changed |= want("actors", rid(d, k))
        changed |= want("sources", rid(d, "publication"))
        for s in d.get("sources") or []:
            changed |= want("sources", s.get("@id"))
        for e in p.get("exchanges") or []:
            changed |= want("flows", rid(e, "flow"))
            changed |= want("processes", rid(e, "defaultProvider"))
            changed |= want("flow_properties", rid(e, "flowProperty"))
    for i in list(sel["flows"]):
        f = lget("flows", i)
        changed |= want("locations", rid(f, "location"))
        for fp in f.get("flowProperties") or []:
            changed |= want("flow_properties", rid(fp, "flowProperty"))
    for i in list(sel["flow_properties"]):
        changed |= want("unit_groups", rid(lget("flow_properties", i), "unitGroup"))

out = {
    "library": lib_meta["name"],
    "url": next(x["url"] for x in olca["libraries"] if x["id"] == lib_meta["name"]),
    "retrieved": retrieved,
    "licence": "CC0 1.0 Universal (Federal LCA Commons)",
    "library_file_bytes": len(lib_raw),
    "library_file_sha256": sha256(lib_raw),
    "meta_zip_sha256": sha256(meta_raw),
    "meta_schema": json.loads(mz.read("openlca.json")),
    "library_object_counts": {k: len(v) for k, v in L.items()},
    "selected_counts": {k: len(v) for k, v in sel.items()},
    "not_found": {k: sorted(v) for k, v in not_found.items() if v},
    "objects": {k: [lget(k, i) for i in sorted(v)] for k, v in sel.items() if v},
}
with open(OUT, "w", encoding="utf-8") as fh:
    json.dump(out, fh, ensure_ascii=False, indent=1)
print(json.dumps({k: out[k] for k in out if k != "objects"}, indent=1))
print("written:", OUT, os.path.getsize(OUT), "bytes")
