"""Build the class semantic models that the agent's schema tools read (see :mod:`riddle_baseline.schema_build`).

    python scripts/build_csm.py --from-database      # the source database decides, with a witness for every yes
    python scripts/build_csm.py --install            # copy the built models to where the agent reads them
    python scripts/build_csm.py --verify-witnesses   # put every witness to the endpoint
    python scripts/build_csm.py                      # every family, confirmed at the endpoints
    python scripts/build_csm.py --only EPA_TRI NPD
    python scripts/build_csm.py --offline            # from the cached endpoint answers only
    python scripts/build_csm.py --check-database     # compare every endpoint answer with the database's
    python scripts/build_csm.py --database           # endpoint first; what it does not answer, the database decides

The models of the baseline runs are built with ``--from-database`` and then installed with ``--install``.

Input: ``<RIDDLE_ROOT>/endpoints/<endpoint>/`` — the R2RML mapping (``*.r2rml.ttl``) and the ontology files each
endpoint serves; ``data/csm_comment_edits.json`` (descriptions of classes and properties as the models show them).
Output: ``<RIDDLE_DATA_DIR>/csm_build/<FAMILY>/class_semantic_models/*.ttl`` and ``build.json`` (inputs with
checksums, what was dropped, what the endpoint did not answer). ``--install`` replaces the models the agent reads
(``<RIDDLE_DATA_DIR>/datasets/<FAMILY>/class_semantic_models/``).

Every question to an endpoint and its outcome is kept in ``csm_build/<FAMILY>/endpoint_answers.jsonl``: a second
build asks only what is new, ``--offline`` builds from the file alone, ``--retry-unanswered`` asks again what got
no answer. Families run in parallel (one query at a time per endpoint). The endpoint modes reach every family
under the name of its directory (``RIDDLE_PORT_MAP`` lists endpoints that the catalogue does not offer, such as
``catena_x``).

The database steps need read access to the PostgreSQL databases the mappings read (``RIDDLE_BUILD_DB_*``; the
databases of the Zenodo record, loaded with ``release/load_raw.py``), see :mod:`riddle_baseline.schema_sql`.

``--from-database`` builds the models from the database alone: every question is answered there, on all rows,
and every "yes" comes with a witness (a triple that shows it). Nothing stays unconfirmed. The witnesses are kept
in ``database_answers.jsonl`` and written as a small graph, ``witness_graph.nt``, in which every statement of
the models occurs once.

``--verify-witnesses`` puts every witness to the endpoint as a question with nothing left open and writes
``witness_check.json``: every statement of the models must be confirmed there.

``--check-database`` answers every question an endpoint did answer in an earlier build from the database as well
and writes the comparison to ``database_check.json``; the two must agree on every question. This is the check for
the statements that have no witness (the database found no row; the endpoint said no).

``--database`` is the mixed build: the endpoint is asked first, the database decides what it does not answer.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

from riddle_baseline.benchmark.endpoints import endpoint_url
from riddle_baseline.config import benchmark_dir, datasets_dir, get_settings
from riddle_baseline.schema_build import (
    BUILDER_VERSION,
    RESOURCE,
    Endpoint,
    Names,
    Ontology,
    candidates,
    confirm,
    parse_r2rml,
    sha256,
    write_models,
)
from riddle_baseline.schema_sql import Database, check, generators, n_triples, read_lenses, verify, witness_graph

# Endpoint directories whose endpoint has another name than the directory.
FAMILY_OF = {"openfoodfacts": ("OPENFOODFACTS", "off")}
# Copies of another directory's mapping (the participants of CATENA_X), and EU_VOCABULARIES, whose models are
# taken from its RDF graph and ship with the baseline (data/datasets/EU_VOCABULARIES/).
SKIPPED = {"eu_vocabularies", "cx_material", "cx_oem", "cx_tier1", "cx_tier2"}


# The database a family's mapping reads, where it is not named like the family.
DATABASE_OF = {"GLEIF_L1": "gleif", "GLEIF_L2": "gleif", "GHG_FACTORS": "ghg", "OPENFOODFACTS": "openfoodfacts"}
# A statement that runs longer than this stops the build with an error; it is never turned into "unknown".
STATEMENT_SECONDS = 3600
RECONNECTS = 8  # how often a lost database connection is opened again for one statement


def open_database(family: str, source: Path, mapping_graph, ontology: Ontology, out: Path) -> Database:
    """The family's source database as an answerer of the builder's questions (read-only session)."""
    import psycopg2

    settings = get_settings()
    if not (settings.build_db_host and settings.build_db_user):
        sys.exit("the database is needed: set RIDDLE_BUILD_DB_HOST, RIDDLE_BUILD_DB_PORT, RIDDLE_BUILD_DB_USER and "
                 "RIDDLE_BUILD_DB_PASSWORD")
    session: dict = {}

    def connect() -> None:
        connection = psycopg2.connect(host=settings.build_db_host, port=settings.build_db_port,
                                      user=settings.build_db_user, password=settings.build_db_password,
                                      dbname=DATABASE_OF.get(family, family.lower()), connect_timeout=20,
                                      application_name="riddle_build_csm")
        connection.set_session(readonly=True, autocommit=True)
        cursor = session["cursor"] = connection.cursor()
        # The joins compare texts, so no index helps; a nested loop over two large tables would not end when
        # there is no match, and a merge join sorts millions of texts first. A hash join reads each side once;
        # with enough memory for the session it does so without writing to disk.
        cursor.execute("SET enable_nestloop = off")
        cursor.execute("SET enable_mergejoin = off")
        cursor.execute("SET work_mem = '512MB'")
        # The statements name their joins in the order row, subject's class, object's class; kept, each join is
        # on a full key and no two sets of keys are joined with each other.
        cursor.execute("SET join_collapse_limit = 1")
        # a timestamp with time zone is written in the session's zone; the endpoints run in UTC
        cursor.execute("SET TimeZone = 'UTC'")
        cursor.execute(f"SET statement_timeout = {STATEMENT_SECONDS * 1000}")

    def run(sql: str) -> list[tuple]:
        """One statement. A lost connection is opened again and the statement repeated; a statement the database
        rejects or cancels raises."""
        for attempt in range(1, RECONNECTS + 2):
            try:
                if "cursor" not in session:
                    connect()
                session["cursor"].execute(sql)
                return session["cursor"].fetchall()
            except (psycopg2.OperationalError, psycopg2.InterfaceError) as exc:
                if isinstance(exc, psycopg2.extensions.QueryCanceledError) or attempt > RECONNECTS:
                    raise
                session.pop("cursor", None)
                print(f"  {family}: database connection lost ({str(exc).splitlines()[0][:80]}); "
                      f"again in {20 * attempt} s", flush=True)
                time.sleep(20 * attempt)
        raise AssertionError("unreachable")

    type_names = dict(run("SELECT oid, typname FROM pg_type"))
    types: dict[str, dict[str, str]] = {}

    def column_types(from_item: str) -> dict[str, str]:
        if from_item not in types:
            run(f"SELECT * FROM {from_item} AS c LIMIT 0")
            types[from_item] = {column.name: type_names[column.type_code]
                                for column in session["cursor"].description}
        return types[from_item]

    lens_files = sorted(source.glob("*.lenses.json"))
    lenses = read_lenses(lens_files[0]) if lens_files else {}
    return Database(generators(mapping_graph, ontology, lenses, column_types), run, column_types,
                    out / "database_answers.jsonl")


def families(served: Path) -> dict[str, tuple[Path, str]]:
    out = {}
    for d in sorted(p for p in served.iterdir() if p.is_dir() and p.name not in SKIPPED):
        family, endpoint = FAMILY_OF.get(d.name, (d.name.removesuffix("_ontop").upper(), d.name.removesuffix("_ontop")))
        out[family] = (d, endpoint)
    return out


def load_edits(path: Path) -> dict[tuple[str, str], str]:
    if not path.exists():
        return {}
    return {(e["term"], e["kind"]): e["new"] for e in json.loads(path.read_text(encoding="utf-8"))}


def inputs(source: Path) -> tuple[list[Path], list[Path], list[Path]]:
    mapping_files = sorted(source.glob("*.r2rml.ttl"))
    ontology_files = sorted(f for f in source.iterdir() if f.is_file() and not f.name.endswith(".r2rml.ttl")
                            and f.suffix in (".ttl", ".owl", ".rdf"))
    other_files = sorted(f for f in source.iterdir() if f.is_file() and f not in mapping_files + ontology_files)
    return mapping_files, ontology_files, other_files


def check_database(family: str, source: Path, root: Path) -> dict:
    """Every answer the endpoint gave, compared with the database's answer to the same question."""
    t0 = time.time()
    mapping_files, ontology_files, _ = inputs(source)
    _, mapping_graph = parse_r2rml(mapping_files)
    database = open_database(family, source, mapping_graph, Ontology.load(ontology_files), root / family)

    def progress(i: int, n: int) -> None:
        if i % 500 == 0:
            print(f"  {family}: question {i}/{n}  ({len(database.statements)} statements, "
                  f"{database.seconds:.0f} s in the database)", flush=True)

    report = check(database, root / family / "endpoint_answers.jsonl", progress)
    report["family"], report["seconds"] = family, round(time.time() - t0, 1)
    (root / family / "database_check.json").write_text(
        json.dumps(report, indent=1, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    print(f"{family}: {report['agree']} of {report['answered_by_endpoint']} endpoint answers agree with the "
          f"database, {len(report['disagree'])} differ; {report['statements']} statements, {report['seconds']} s",
          flush=True)
    return report


def stored_witnesses(answers: Path) -> dict[str, object]:
    out: dict[str, object] = {}
    for line in answers.read_text(encoding="utf-8").splitlines():
        record = json.loads(line)
        if record.get("w") is not None:
            out[record["q"]] = record["w"]
    return out


def verify_witnesses(family: str, endpoint_id: str, root: Path, timeout: float, retry: bool) -> dict:
    """Every witness of the family's build, asked at the endpoint with nothing left open."""
    t0 = time.time()
    out = root / family
    witnesses = stored_witnesses(out / "database_answers.jsonl")
    endpoint = Endpoint(endpoint_url(endpoint_id), out / "witness_answers.jsonl", timeout, retry=retry)

    def progress(i: int, n: int) -> None:
        if i % 500 == 0:
            print(f"  {family}: witness {i}/{n}  ({endpoint.asked} asked now)", flush=True)

    report = verify(witnesses, endpoint._run, progress)
    report |= {"family": family, "endpoint": endpoint_id, "asked_now": endpoint.asked,
               "seconds": round(time.time() - t0, 1)}
    for entry in report["unanswered"]:
        entry["why"] = endpoint.failures.get(entry["question"], "")
    (out / "witness_check.json").write_text(json.dumps(report, indent=1, ensure_ascii=False, sort_keys=True),
                                            encoding="utf-8")
    print(f"{family}: {report['confirmed']} of {report['statements']} statements confirmed at the endpoint, "
          f"{len(report['refuted'])} refuted, {len(report['unanswered'])} not answered; {report['seconds']} s",
          flush=True)
    return report


def build(family: str, source: Path, endpoint_id: str, root: Path, offline: bool, timeout: float,
          keep_empty: bool, edits: dict[tuple[str, str], str], retry: bool = False, use_database: bool = False,
          from_database: bool = False) -> dict:
    t0 = time.time()
    mapping_files, ontology_files, other_files = inputs(source)
    maps, mapping_graph = parse_r2rml(mapping_files)
    ontology = Ontology.load(ontology_files)
    cands = candidates(maps, ontology)
    out = root / family
    out.mkdir(parents=True, exist_ok=True)
    database = open_database(family, source, mapping_graph, ontology, out) if use_database or from_database else None
    if from_database:  # no endpoint and no file of its answers: every question goes to the database
        endpoint = Endpoint(None, None, database=database)
    else:
        endpoint = Endpoint(None if offline else endpoint_url(endpoint_id), out / "endpoint_answers.jsonl", timeout,
                            retry=retry, database=database)

    def progress(i: int, n: int, cls: str) -> None:
        if i % 10 == 0:
            print(f"  {family}: class {i}/{n}  ({endpoint.asked} questions asked)", flush=True)

    model = confirm(cands, ontology, endpoint, progress)
    names = Names([mapping_graph, ontology.graph])
    written = write_models(model, cands, ontology, names, out / "class_semantic_models", edits, keep_empty)
    report = {
        "family": family, "builder": BUILDER_VERSION, "built": date.today().isoformat(), "endpoint": endpoint_id,
        "inputs": {f.name: sha256(f) for f in mapping_files + ontology_files},
        "served_but_not_read": [f.name for f in other_files],  # e.g. Ontop lenses: they shape the SQL, not the graph
        "triples_maps": len(maps), "candidate_pairs": sum(len(p) for p in cands.pairs.values()),
        "classes": len(written),
        "class_property_pairs": sum(len(c.attributes) + len(c.links) for c in model.classes.values()),
        "classes_without_instances": sorted(c for c, e in model.classes.items() if e.has_instances is False),
        "resources_without_class": sorted(cands.untyped) if RESOURCE in model.classes else [],
        "classes_computed_from_data": cands.dynamic_classes,
        "derived_prefixes": names.derived,
        "dropped": model.dropped, "unconfirmed": model.unconfirmed,
        "questions_not_answered": endpoint.failures,
        "decided_by": "the source database, with a witness for every yes" if from_database else "the endpoint",
        # the questions the source database decided (riddle_baseline.schema_sql): all of them, or those the endpoint left open
        "answered_by_database": len(endpoint.by_database) if from_database else endpoint.by_database,
        "questions_asked_now": endpoint.asked, "seconds": round(time.time() - t0, 1),
    }
    if database is not None:
        asked = {q: w for q, w in database.witnesses.items() if q in endpoint.by_database}
        lines = n_triples(witness_graph(asked))
        (out / "witness_graph.nt").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
        report |= {"witnesses": len(asked), "witness_graph_triples": len(lines),
                   "database_seconds": round(database.seconds, 1), "database_statements": len(database.statements)}
    (out / "build.json").write_text(json.dumps(report, indent=1, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    print(f"{family}: {report['classes']} classes, {report['class_property_pairs']} pairs, dropped "
          f"{len(model.dropped)}, unconfirmed {len(model.unconfirmed)}, asked {endpoint.asked}, "
          f"by the database {len(endpoint.by_database)}, {report['seconds']} s", flush=True)
    return report


def install(root: Path) -> None:
    for built in sorted(p for p in root.iterdir() if (p / "class_semantic_models").is_dir()):
        target = datasets_dir() / built.name / "class_semantic_models"
        target.mkdir(parents=True, exist_ok=True)
        for old in target.glob("*.ttl"):
            old.unlink()
        for f in sorted((built / "class_semantic_models").glob("*.ttl")):
            shutil.copy2(f, target / f.name)
        shutil.copy2(built / "build.json", datasets_dir() / built.name / "csm_build.json")
        print(f"installed {built.name}: {len(list(target.glob('*.ttl')))} classes")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--served", type=Path, default=None, help="the endpoint directories; default: "
                                                              "<RIDDLE_ROOT>/endpoints")
    ap.add_argument("--root", type=Path, default=None, help="build directory; default: <RIDDLE_DATA_DIR>/csm_build")
    ap.add_argument("--only", nargs="*", help="families to build")
    ap.add_argument("--offline", action="store_true", help="use the cached endpoint answers only")
    ap.add_argument("--timeout", type=float, default=20.0, help="seconds an endpoint may take for one question")
    ap.add_argument("--retry-unanswered", action="store_true",
                    help="ask again what the endpoint did not answer last time (use with a longer --timeout)")
    ap.add_argument("--workers", type=int, default=4, help="families built at a time")
    ap.add_argument("--drop-empty", action="store_true", help="leave out classes the endpoint has no instance of")
    ap.add_argument("--database", action="store_true",
                    help="let the source database decide what the endpoint does not answer (RIDDLE_BUILD_DB_*)")
    ap.add_argument("--from-database", action="store_true",
                    help="let the source database decide every question, with a witness for every yes")
    ap.add_argument("--verify-witnesses", action="store_true",
                    help="put every witness of the build to the endpoint; builds nothing")
    ap.add_argument("--check-database", action="store_true",
                    help="compare every endpoint answer with the database's answer; builds nothing")
    ap.add_argument("--install", action="store_true", help="copy the built models to where the agent reads them")
    args = ap.parse_args()
    root = args.root or get_settings().data_dir / "csm_build"
    if args.install:
        install(root)
        return
    served = args.served or benchmark_dir() / "endpoints"
    todo = {f: v for f, v in families(served).items() if not args.only or f in {o.upper() for o in args.only}}
    edits = load_edits(get_settings().data_dir / "csm_comment_edits.json")
    failed = []

    def one(item) -> None:
        family, (source, endpoint_id) = item
        try:
            if args.check_database:
                check_database(family, source, root)
                return
            if args.verify_witnesses:
                verify_witnesses(family, endpoint_id, root, args.timeout, args.retry_unanswered)
                return
            build(family, source, endpoint_id, root, args.offline, args.timeout, not args.drop_empty, edits,
                  args.retry_unanswered, args.database, args.from_database)
        except Exception as exc:  # noqa: BLE001 — reported, the other families go on
            failed.append(family)
            print(f"{family}: FAILED {type(exc).__name__}: {exc}", flush=True)

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        list(pool.map(one, todo.items()))
    if failed:
        sys.exit(f"failed: {', '.join(failed)}")


if __name__ == "__main__":
    main()
