# federation/ — the FedX federation endpoint

The federation endpoint of RIDDLE is FedX (RDF4J 6.0.0), run unmodified and
exposed as a SPARQL endpoint by `FedXServer.java`. How the federation fits into
the data space, which cross-source joins exist and how federated queries are
written: `../docs/FEDERATION.md`.

## Why a separate server

FedX bundles source selection by default (`enableGroupedSourceSelection=true`)
and generates one query `BIND(EXISTS { ... } AS ?stmt_i)` per member instead of
many `ASK` probes. According to the
[Ontop compliance documentation](https://ontop-vkg.org/guide/compliance), Ontop
supports `EXISTS` only "when it can be translated into a bottom-up manner, i.e.
using a left join", that is, only with common variables. The bundled
`BIND(EXISTS{...})` has none, so every Ontop member rejects it:

```
it.unibz.inf.ontop.exception.OntopUnsupportedInputQueryException:
The EXISTS operator is not supported with no common variables.
```

Source selection would therefore fail before any data is read.
`fedx:supportsASKQueries false` (from the
[RDF4J federation documentation](https://rdf4j.org/documentation/programming/federation/))
does not help: it affects the individual probe, not the bundled variant. The
option `enableGroupedSourceSelection` exists in `FedXConfig` but not in
`FedXRepositoryConfig`, the class that reads a repository's `config.ttl`, so it is
not reachable through the RDF4J server or workbench.

`FedXServer` therefore starts FedX through the official Java API with the option
switched off:

```java
FedXConfig config = new FedXConfig()
    .withEnableGroupedSourceSelection(false);

Repository repo = FedXFactory.newFederation()
    .withConfig(config)
    .withSparqlEndpoints(endpoints)   // one URL per line of members.txt
    .create();
repo.init();
```

Probe forms answered by Ontop:

| Form | Ontop |
|---|---|
| `ASK { ?s ?p ?o }` | yes |
| `ASK { FILTER EXISTS { ?s ?p ?o } }` | no |
| `VALUES` bound join | yes |

## The server

```
java FedXServer <members.txt> [port]
```

- `members.txt`: one SPARQL endpoint URL per line; empty lines and lines starting
  with `#` are ignored. The members are all endpoints offered to the system under
  test (see `../docs/FEDERATION.md`). Host names use hyphens, because the HTTP
  client of RDF4J rejects host names with underscores (HTTP 400).
- `GET/POST /sparql?query=...` (SPARQL Protocol; a POST body can also be
  `application/sparql-query`): SELECT and ASK are answered as
  `application/sparql-results+json`, CONSTRUCT and DESCRIBE as `text/turtle`.
- `GET /health` returns `ok: <n> members`.

Settings, read from environment variables (defaults in brackets):

| Variable | Meaning |
|---|---|
| `FEDX_BOUND_JOIN_BLOCK_SIZE` (250) | bindings per bound-join request; FedX's own default is 25, which multiplies requests over eleven same-schema partitions |
| `FEDX_JOIN_WORKER_THREADS` (48) | join worker threads |
| `FEDX_UNION_WORKER_THREADS` (48) | union worker threads |
| `FEDX_MAX_QUERY_TIME` (120) | hard query time in seconds, so abandoned queries stop |
| `FEDX_HTTP_THREADS` (16) | HTTP handler threads |

```bash
curl -s http://127.0.0.1:18190/health
curl -s -X POST http://127.0.0.1:18190/sparql \
  -H 'Accept: application/sparql-results+json' \
  --data-urlencode 'query=SELECT ...'
```

### Building

`FedXServer.java` is compiled against the libraries of the `rdf4j-server` web
application of the RDF4J 6.0.0 image and runs with the same libraries:

```bash
javac -cp "lib/*" -d classes FedXServer.java
java -Xmx20g -cp "classes:lib/*" FedXServer members.txt 8080
```

The libraries include logback, which takes precedence over slf4j-simple; without
a configuration logback logs DEBUG to the console, and the connection pool writes
a line every second. A `logback.xml` with root level WARN on the classpath
(`classes/`) limits the log to warnings and errors.

## Requirements on the members

- A member that answers a valid request with an error fails the whole federated
  query. Every Ontop member therefore has
  to answer FedX's own requests: an `ASK` per predicate and class of its mapping,
  and an unbound `SELECT ?s ?o { ?s <p> ?o } LIMIT 1`.
- Every Ontop endpoint runs with
  `ontop.allowRetrievingBlackBoxViewMetadataFromDB=true`, so that Ontop reads the
  column types of `rr:sqlQuery` logical tables from the database.
- The served `*_all.ttl` ontologies that import the W3C ORG
  vocabulary (`uspto`, `uk_charity`, `irs990`, `eu_fts`, `chinook`,
  `batterypass12k`, `adventureworks`) omit the 15 triples about the individual
  `org:Head`: with its labels in five languages, Ontop 5.4 fails on
  `skos:prefLabel` queries with DISTINCT or LIMIT 1.
- All Ontop endpoints share one PostgreSQL server. The JDBC
  pool of every endpoint is capped (`jdbc.pool.maxSize=3` for participants, 2 for
  partitions); `max_connections` of PostgreSQL has to exceed the sum of all pools
  (about 235) plus the connections of other clients.
