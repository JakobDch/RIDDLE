# Obtaining the source data

`derby_export/` is produced by `../mapping/extract_zolca.py`;
`agribalyse_lci_counts.json` (Derby vs PostgreSQL row counts) by
`../mapping/load_agribalyse_lci.py`.

## 1. AGRIBALYSE 3.2 Core (openLCA database)

- Public download (free, registration at openLCA Nexus required):
  https://nexus.openlca.org/database/Agribalyse → variant "Agribalyse 3.2 Core"
  (announcement: https://www.openlca.org/agribalyse-3-2-core-is-now-available-for-free/,
  23 June 2026).
- File used here: `agribalyse 3.2 core.zolca`, 190,683,102 bytes.
- Do not use the other Nexus variant "Agribalyse 3.2" with ecoinvent background: it
  requires an ecoinvent licence.

A `.zolca` file is a ZIP archive of an Apache Derby database. Unzip it into an empty
scratch directory (treat its content as untrusted data); the database is the `db/`
folder inside. Derby writes a log into the database on connect, so work on a copy.

## 2. Apache Derby 10.17.1.0 (JDBC driver + `ij` tool)

From Maven Central (Apache License 2.0), into one directory:

- https://repo1.maven.org/maven2/org/apache/derby/derby/10.17.1.0/derby-10.17.1.0.jar → `derby.jar`
- https://repo1.maven.org/maven2/org/apache/derby/derbytools/10.17.1.0/derbytools-10.17.1.0.jar → `derbytools.jar`
- https://repo1.maven.org/maven2/org/apache/derby/derbyshared/10.17.1.0/derbyshared-10.17.1.0.jar → `derbyshared.jar`

Requires Java 21 (Derby 10.17). No openLCA installation is needed.

## 3. Pipeline

```bash
cd ../mapping
python extract_zolca.py --db <scratch>/db --jars <dir with the three jars>   # -> ../data/derby_export/*.csv
python load_agribalyse_lci.py      # -> PostgreSQL database agribalyse_lci (127.0.0.1:55432)
python validate_mapping.py         # static mapping checks
python verify_sparql.py            # SPARQL vs SQL against the running endpoint (:18173)
```

The merged ontology served by the endpoint is `endpoints/agribalyse_lci/agribalyse_lci_all.ttl`.
