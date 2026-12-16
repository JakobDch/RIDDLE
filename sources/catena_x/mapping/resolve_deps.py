# -*- coding: utf-8 -*-
"""Resolves the SAMM model dependencies transitively.

The aspect models reference io.catenax.shared.* models (uuid,
part_classification, business_partner_number, ...). Without them the
SAMM->OWL translator cannot resolve the entities.

Usage: python resolve_deps.py [MODELS_DIR]

MODELS_DIR is a checkout of https://github.com/eclipse-tractusx/sldt-semantic-models
(default: ./sldt-semantic-models in the current directory).
"""
import glob
import os
import re
import sys

S = sys.argv[1] if len(sys.argv) > 1 else \
    "sldt-semantic-models"

ROOTS = [
    "io.catenax.serial_part/3.0.0/SerialPart.ttl",
    "io.catenax.single_level_bom_as_built/3.0.0/SingleLevelBomAsBuilt.ttl",
    "io.catenax.single_level_usage_as_built/3.0.0/SingleLevelUsageAsBuilt.ttl",
    "io.catenax.part_as_specified/3.0.0/PartAsSpecified.ttl",
    "io.catenax.batch/3.0.0/Batch.ttl",
    "io.catenax.just_in_sequence_part/3.0.0/JustInSequencePart.ttl",
]

# index urn namespace -> file
idx = {}
for f in glob.glob(os.path.join(S, "io.catenax*", "*", "*.ttl")):
    txt = open(f, encoding="utf-8", errors="replace").read()
    m = re.search(r"@prefix\s*:\s*<(urn:samm:[^>]+)#>", txt)
    if m:
        idx[m.group(1)] = f
print(f"{len(idx)} models indexed")

seen, queue = set(), [os.path.join(S, r) for r in ROOTS]
while queue:
    p = queue.pop()
    if p in seen or not os.path.exists(p):
        continue
    seen.add(p)
    txt = open(p, encoding="utf-8", errors="replace").read()
    for urn in set(re.findall(r"<(urn:samm:io\.catenax[^>#]+)#", txt)):
        if urn in idx and idx[urn] not in seen:
            queue.append(idx[urn])

print(f"\n{len(seen)} files incl. dependencies:")
for f in sorted(seen):
    print("   ", os.path.relpath(f, S).replace(os.sep, "/"))

out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "files.txt")
with open(out, "w", encoding="utf-8") as fh:
    fh.write("\n".join(sorted(seen)))
print("\nwritten:", out)
