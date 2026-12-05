# -*- coding: utf-8 -*-
"""Downloads the NSTA open data layers completely via the ArcGIS REST API.

The hub's CSV download (open-data-ukcs-transition.hub.arcgis.com/api/download/...) is
asynchronous (HTTP 202, {"status":"ExportingData"}, has to be polled); the REST API answers
immediately and allows exact paging. The host registered as resource URL in data.gov.uk/CKAN,
`data.ogauthority.opendata.arcgis.com`, returns 404; the data are served from
services-eu1.arcgis.com (checked 2026-07-28).

Paging: ArcGIS returns at most `maxRecordCount` (here 2000) objects per request.
`exceededTransferLimit` indicates that further pages follow. We page via
resultOffset, sorted by OBJECTID (without a stable sort order, paging is
not deterministic).
"""
import json, os, ssl, sys, time, urllib.parse, urllib.request

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = "https://services-eu1.arcgis.com/OZMfUznmLTnWccBc/arcgis/rest/services"
OUT = os.path.dirname(os.path.abspath(__file__))
CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE

# One coordinate reference system per subject, except for the wellbores: there ED50
# and WGS84 are both loaded, so that the same geometry exists in two CRS.
LAYERS = {
    "wellbore_tophole_wgs84":   "UKCS_offshore_wellbore_top_holes_(WGS84)",
    "wellbore_tophole_ed50":    "UKCS_offshore_wellbore_top_holes_(ED50)",
    "field":                    "UKCS_offshore_hydrocarbon_fields_(ED50)",
    "field_production":         "UKCS_hydrocarbon_field_production_reports_PPRS_points_(WGS84)",
    "licence":                  "UKCS_offshore_petroleum_licences_(ED50)",
    "licence_block":            "UKCS_offshore_petroleum_licence_blocks_(ED50)",
    "licence_relinquished":     "UKCS_relinquished_petroleum_licence_blocks_(WGS84)",
    "carbon_storage_licence":   "UKCS_current_carbon_storage_licences_(WGS84)",
    "carbon_storage_award":     "UKCS_carbon_storage_provisional_licence_awards_(WGS84)",
    "pipeline":                 "UKCS_offshore_infrastructure_pipeline_linear_(WGS84)",
    "pipeline_removed":         "UKCS_offshore_infrastructure_pipeline_linear_removed_(WGS84)",
    "subsea_point":             "UKCS_offshore_infrastructure_subsea_points_(WGS84)",
    # Surface installations (platforms, FPSOs, ...): current and removed, both
    # WGS84. Snapshot 2026-11-04 (the other layers are from 2026-07-28).
    # The point geometry is kept as WGS84 attributes.
    "surface_point":            "UKCS offshore infrastructure surface points WGS84",
    "surface_point_removed":    "UKCS_offshore_infrastructure_surface_points_removed_(WGS84)",
    "unlicensed_block":         "UKCS_offshore_petroleum_unlicensed_blocks_(WGS84)",
}

PAGE = 2000

# Point layers whose geometry is fetched (outSR=4326) and stored as the
# attributes LONGITUDE_WGS84 / LATITUDE_WGS84; all other layers are fetched
# without geometry.
POINT_GEOMETRY = {"surface_point", "surface_point_removed"}


def _get(url, tries=4):
    for a in range(tries):
        try:
            with urllib.request.urlopen(url, timeout=300, context=CTX) as r:
                return json.load(r)
        except Exception as e:                      # noqa: BLE001
            if a == tries - 1:
                raise
            print(f"      retry {a+1}/{tries-1} ({type(e).__name__})")
            time.sleep(3 * (a + 1))
    return None


def discover_layer(svc):
    """Determines the layer ID, which is not always 0 (checked 2026-07-28):
    relinquishments are on layer 19, the infrastructure layers on 1."""
    j = _get(f"{BASE}/{urllib.parse.quote(svc)}/FeatureServer?f=json")
    lay = (j.get("layers") or []) + (j.get("tables") or [])
    return lay[0]["id"] if lay else 0


def layer_url(svc, n=0):
    return f"{BASE}/{urllib.parse.quote(svc)}/FeatureServer/{n}"


def fetch(key, svc):
    root = layer_url(svc, discover_layer(svc))
    meta = _get(root + "?f=json")
    if "fields" not in meta:
        print(f"[SKIP] {key:24s} no 'fields' -> {str(meta)[:110]}")
        return None
    fields = [f["name"] for f in meta["fields"] if f["type"] != "esriFieldTypeGeometry"]
    geom = key in POINT_GEOMETRY
    if geom:
        fields += ["LONGITUDE_WGS84", "LATITUDE_WGS84"]
    total = _get(root + "/query?where=1%3D1&returnCountOnly=true&f=json").get("count")

    rows, offset = [], 0
    while True:
        q = (root + "/query?where=1%3D1&outFields=*"
             + ("&returnGeometry=true&outSR=4326" if geom else "&returnGeometry=false")
             + f"&orderByFields=OBJECTID&resultOffset={offset}"
             f"&resultRecordCount={PAGE}&f=json")
        j = _get(q)
        feats = j.get("features", [])
        for ft in feats:
            a = ft["attributes"]
            if geom:
                g = ft.get("geometry") or {}
                a["LONGITUDE_WGS84"], a["LATITUDE_WGS84"] = g.get("x"), g.get("y")
            rows.append(a)
        if not feats or not j.get("exceededTransferLimit"):
            break
        offset += len(feats)
        print(f"      ... {len(rows)}/{total}")

    path = os.path.join(OUT, f"{key}.json")
    json.dump({"service": svc, "fetched": time.strftime("%Y-%m-%d"),
               "fields": fields, "rows": rows},
              open(path, "w", encoding="utf-8"))
    flag = "OK " if (total is None or len(rows) == total) else "PARTIAL"
    print(f"[{flag}] {key:24s} {len(rows):>7d} rows / {len(fields):>3d} columns"
          f"  (layer reports {total})")
    return len(rows)


def pack(update=False):
    """Bundles the layers into nsta_layers.zip (222 MB -> ~16 MB) and removes
    the raw files. The loader reads preferably from the zip.
    update=True replaces/adds only the freshly fetched layers and keeps the
    other members of the zip unchanged."""
    import zipfile
    zp = os.path.join(OUT, "nsta_layers.zip")
    names = sorted(f for f in os.listdir(OUT) if f.endswith(".json"))
    if not names:
        return
    keep = {}
    if update and os.path.exists(zp):
        with zipfile.ZipFile(zp) as z:
            keep = {n: z.read(n) for n in z.namelist() if n not in names}
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for n, b in sorted(keep.items()):
            z.writestr(n, b)
        for f in names:
            z.write(os.path.join(OUT, f), f)
    for f in names:
        os.remove(os.path.join(OUT, f))
    print(f"[OK ] packed -> nsta_layers.zip "
          f"({os.path.getsize(zp)/1e6:.1f} MB, {len(names)} layers)")


if __name__ == "__main__":
    # Usage: fetch_nsta.py [--out DIR] [--update-zip] [key ...]
    #   key ...       fetch only these LAYERS keys (default: all)
    #   --out DIR     write the JSON dumps to DIR (no packing)
    #   --update-zip  replace/add only the fetched layers in nsta_layers.zip
    args = sys.argv[1:]
    update = "--update-zip" in args
    if "--out" in args:
        k = args.index("--out")
        OUT = os.path.abspath(args[k + 1])
        del args[k:k + 2]
    keys = [a for a in args if not a.startswith("--")]
    if keys:
        LAYERS = {k: LAYERS[k] for k in keys}
    print("=" * 78)
    print("NSTA Open Data -> local JSON dumps (ArcGIS REST, fully paged)")
    print("=" * 78)
    got = {}
    for k, s in LAYERS.items():
        try:
            n = fetch(k, s)
            if n is not None:
                got[k] = n
        except Exception as e:                      # noqa: BLE001
            print(f"[FAIL] {k:24s} {type(e).__name__}: {e}")
    print("-" * 78)
    print(f"{len(got)} layers fetched, {sum(got.values())} rows in total")
    if OUT != os.path.dirname(os.path.abspath(__file__)):
        print(f"[OK ] JSON dumps left in {OUT} (no packing)")
    elif len(got) == len(LAYERS):
        pack(update=update or bool(keys))
    else:
        print("[WARN] not all layers fetched -> no packing, .json files stay")
