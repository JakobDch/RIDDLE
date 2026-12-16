# -*- coding: utf-8 -*-
"""Fetches selected CSVs from the Zenodo open-MaStR ZIP via HTTP range requests.

The ZIP is 1.4 GB (~8.1 GB unpacked). Only the members we need are downloaded:
the central directory is read first, then each wanted member is streamed and
inflated chunk by chunk (no member is held in memory as a whole).

Usage:
    python fetch_mastr.py [OUT_DIR] [table ...]

    OUT_DIR  target directory (default: sources/mastr/data)
    table    restrict to these tables (e.g. solar storage grid_connections);
             default: all tables in WANT

All members in WANT are fetched whole, including the large ones (solar,
grid_connections, storage); `load_mastr.py` loads all of their rows.
"""
import sys, struct, os, time, zlib, requests
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

URL = "https://zenodo.org/records/14783581/files/bnetza_open_mastr_2025-02-09.zip"
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
ONLY = set(sys.argv[2:])
os.makedirs(OUT, exist_ok=True)

s = requests.Session()
s.headers["User-Agent"] = "riddle-benchmark/1.0"

h = s.head(URL, allow_redirects=True, timeout=60)
size = int(h.headers["Content-Length"])
print(f"ZIP size: {size/1e6:.1f} MB | range support: {h.headers.get('Accept-Ranges')}")


def get(a, b, tries=8):
    for k in range(tries):
        try:
            r = s.get(URL, headers={"Range": f"bytes={a}-{b}"}, timeout=300)
            r.raise_for_status()
            if len(r.content) != b - a + 1:
                raise IOError(f"short read {len(r.content)} of {b - a + 1}")
            return r.content
        except (requests.RequestException, IOError) as e:
            if k == tries - 1:
                raise
            print(f"      retry {k + 1} after {e}", flush=True)
            time.sleep(10 * (k + 1))


# End of central directory
tail = get(max(0, size - 70000), size - 1)
p = tail.rfind(b"PK\x05\x06")
if p < 0:
    raise SystemExit("EOCD not found")
cd_size, cd_off = struct.unpack("<II", tail[p + 12:p + 20])
if cd_off == 0xFFFFFFFF:  # ZIP64
    p64 = tail.rfind(b"PK\x06\x06")
    cd_size, cd_off = struct.unpack("<QQ", tail[p64 + 40:p64 + 56])
cd = get(cd_off, cd_off + cd_size - 1)

entries = []
i = 0
while i < len(cd) - 4 and cd[i:i+4] == b"PK\x01\x02":
    (csize, usize) = struct.unpack("<II", cd[i+20:i+28])
    nlen, elen, clen = struct.unpack("<HHH", cd[i+28:i+34])
    lho = struct.unpack("<I", cd[i+42:i+46])[0]
    name = cd[i+46:i+46+nlen].decode("utf-8", "replace")
    extra = cd[i+46+nlen:i+46+nlen+elen]
    if usize == 0xFFFFFFFF or csize == 0xFFFFFFFF or lho == 0xFFFFFFFF:
        j = 0
        while j < len(extra) - 4:
            hid, hsz = struct.unpack("<HH", extra[j:j+4])
            if hid == 0x0001:
                vals = extra[j+4:j+4+hsz]
                k = 0
                if usize == 0xFFFFFFFF:
                    usize = struct.unpack("<Q", vals[k:k+8])[0]; k += 8
                if csize == 0xFFFFFFFF:
                    csize = struct.unpack("<Q", vals[k:k+8])[0]; k += 8
                if lho == 0xFFFFFFFF:
                    lho = struct.unpack("<Q", vals[k:k+8])[0]; k += 8
                break
            j += 4 + hsz
    entries.append((name, lho, csize, usize))
    i += 46 + nlen + elen + clen

print(f"\n{len(entries)} members in the ZIP:")
for n, lho, cs, us in sorted(entries, key=lambda x: -x[3]):
    print(f"   {n[:52]:54s} {us/1e6:9.1f} MB unpacked ({cs/1e6:7.1f} MB compressed)")

# Scope: electricity generation + administration, without gas and consumers
WANT = ["nuclear", "hydro", "gsgk", "biomass", "combustion", "wind", "solar", "storage",
        "market_actors", "market_roles", "permit", "grid_connections", "grids",
        "locations_extended", "balancing_area", "storage_units", "retrofit_units",
        "changed_dso_assignment", "deleted_units", "deleted_market_actors"]
if ONLY:
    WANT = [w for w in WANT if w in ONLY]


def table_of(name):
    b = os.path.basename(name)
    return b.replace("bnetza_mastr_", "").replace("_raw.csv", "").replace(".csv", "")


sel = [e for e in entries if table_of(e[0]) in WANT]
print(f"\nSelected: {len(sel)} files")

CHUNK = 32 * 1024 * 1024
for name, lho, csize, usize in sorted(sel, key=lambda x: x[3]):
    out = os.path.join(OUT, os.path.basename(name))
    if os.path.exists(out) and os.path.getsize(out) == usize:
        print(f"   skip (present): {os.path.basename(name)}")
        continue
    print(f"   fetching {os.path.basename(name)} ({csize/1e6:.1f} MB compressed, "
          f"{usize/1e6:.1f} MB unpacked)...", flush=True)
    lfh = get(lho, lho + 29)
    nlen2, elen2 = struct.unpack("<HH", lfh[26:30])
    start = lho + 30 + nlen2 + elen2
    d = zlib.decompressobj(-15)
    written = 0
    with open(out + ".part", "wb") as f:
        pos = start
        while pos < start + csize:
            end = min(pos + CHUNK, start + csize) - 1
            f.write(d.decompress(get(pos, end)))
            pos = end + 1
        f.write(d.flush())
        written = f.tell()
    if written != usize:
        raise SystemExit(f"size mismatch for {name}: {written} != {usize}")
    os.replace(out + ".part", out)
    print(f"      -> {written/1e6:.1f} MB")

print("\nDone. Content:")
for f in sorted(os.listdir(OUT)):
    print(f"   {f:52s} {os.path.getsize(os.path.join(OUT,f))/1e6:8.1f} MB")
