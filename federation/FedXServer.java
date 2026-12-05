import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;
import org.eclipse.rdf4j.federated.FedXConfig;
import org.eclipse.rdf4j.federated.FedXFactory;
import org.eclipse.rdf4j.query.BooleanQuery;
import org.eclipse.rdf4j.query.GraphQuery;
import org.eclipse.rdf4j.query.GraphQueryResult;
import org.eclipse.rdf4j.query.Query;
import org.eclipse.rdf4j.query.QueryResults;
import org.eclipse.rdf4j.query.TupleQuery;
import org.eclipse.rdf4j.query.TupleQueryResult;
import org.eclipse.rdf4j.query.resultio.BooleanQueryResultFormat;
import org.eclipse.rdf4j.query.resultio.QueryResultIO;
import org.eclipse.rdf4j.query.resultio.TupleQueryResultFormat;
import org.eclipse.rdf4j.rio.RDFFormat;
import org.eclipse.rdf4j.rio.Rio;
import org.eclipse.rdf4j.repository.Repository;
import org.eclipse.rdf4j.repository.RepositoryConnection;

import java.io.ByteArrayOutputStream;
import java.io.OutputStream;
import java.net.InetSocketAddress;
import java.net.URLDecoder;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.Executors;

/**
 * Minimal SPARQL endpoint over a FedX federation.
 *
 * Purpose: run FedX with {@code enableGroupedSourceSelection=false}. Grouped
 * source selection generates {@code BIND(EXISTS {...})} without common
 * variables, which Ontop cannot translate
 * (OntopUnsupportedInputQueryException). The option cannot be set
 * declaratively through FedXRepositoryConfig, hence this service instead of
 * the rdf4j-workbench repository configuration.
 *
 * FedX itself is unmodified; it is only configured through the official
 * FedXFactory API.
 *
 * Usage:    java FedXServer <members.txt> [port]
 * Endpoint: GET/POST /sparql?query=...   (SPARQL Protocol: SELECT and ASK as
 *           application/sparql-results+json, CONSTRUCT/DESCRIBE as text/turtle)
 *           GET      /health
 */
public class FedXServer {

    private static Repository repo;
    private static int maxQueryTime;

    private static int envInt(String name, int fallback) {
        String v = System.getenv(name);
        return v == null || v.isBlank() ? fallback : Integer.parseInt(v.trim());
    }

    public static void main(String[] args) throws Exception {
        String membersFile = args.length > 0 ? args[0] : "/work/members.txt";
        int port = args.length > 1 ? Integer.parseInt(args[1]) : 8080;

        List<String> endpoints = new ArrayList<>();
        for (String line : Files.readAllLines(Path.of(membersFile))) {
            String s = line.trim();
            if (!s.isEmpty() && !s.startsWith("#")) {
                endpoints.add(s);
            }
        }

        // Stock FedX (RDF4J 6.0.0); only documented FedXConfig parameters are set. Values come from
        // the environment; the defaults suit the partitioned data space (see docs/FEDERATION.md):
        // block size 250 instead of FedX's 25 (fewer bound-join requests over 11 same-schema
        // partitions), 48 join/union workers, and a hard query time of 120 s so abandoned queries stop.
        int blockSize = envInt("FEDX_BOUND_JOIN_BLOCK_SIZE", 250);
        int joinThreads = envInt("FEDX_JOIN_WORKER_THREADS", 48);
        int unionThreads = envInt("FEDX_UNION_WORKER_THREADS", 48);
        maxQueryTime = envInt("FEDX_MAX_QUERY_TIME", 120);
        FedXConfig config = new FedXConfig()
                .withEnableGroupedSourceSelection(false)   // <- the essential setting
                .withEnforceMaxQueryTime(maxQueryTime)
                .withBoundJoinBlockSize(blockSize)
                .withJoinWorkerThreads(joinThreads)
                .withUnionWorkerThreads(unionThreads);

        repo = FedXFactory.newFederation()
                .withConfig(config)
                .withSparqlEndpoints(endpoints)
                .create();
        repo.init();

        System.out.println("FedX federation ready: " + endpoints.size()
                + " members, enableGroupedSourceSelection=false, boundJoinBlockSize=" + blockSize
                + ", joinWorkerThreads=" + joinThreads + ", unionWorkerThreads=" + unionThreads
                + ", enforceMaxQueryTime=" + maxQueryTime + "s, port " + port);

        HttpServer server = HttpServer.create(new InetSocketAddress(port), 0);
        server.createContext("/sparql", FedXServer::handleSparql);
        server.createContext("/health", ex -> respond(ex, 200, "text/plain",
                ("ok: " + endpoints.size() + " members\n").getBytes(StandardCharsets.UTF_8)));
        server.setExecutor(Executors.newFixedThreadPool(envInt("FEDX_HTTP_THREADS", 16)));
        server.start();

        Runtime.getRuntime().addShutdownHook(new Thread(() -> {
            try {
                repo.shutDown();
            } catch (Exception ignored) {
                // ignored during shutdown
            }
        }));
    }

    private static void handleSparql(HttpExchange ex) {
        try {
            String query = extractQuery(ex);
            if (query == null || query.isBlank()) {
                respond(ex, 400, "text/plain", "missing query parameter\n"
                        .getBytes(StandardCharsets.UTF_8));
                return;
            }
            try (RepositoryConnection conn = repo.getConnection()) {
                Query q = conn.prepareQuery(query);
                q.setMaxExecutionTime(maxQueryTime);
                ByteArrayOutputStream out = new ByteArrayOutputStream();
                String contentType = "application/sparql-results+json";
                if (q instanceof TupleQuery tq) {
                    try (TupleQueryResult res = tq.evaluate()) {
                        QueryResultIO.writeTuple(res, TupleQueryResultFormat.JSON, out);
                    }
                } else if (q instanceof BooleanQuery bq) {
                    QueryResultIO.writeBoolean(bq.evaluate(), BooleanQueryResultFormat.JSON, out);
                } else if (q instanceof GraphQuery gq) {
                    try (GraphQueryResult res = gq.evaluate()) {
                        Rio.write(QueryResults.asModel(res), out, RDFFormat.TURTLE);
                    }
                    contentType = "text/turtle";
                } else {
                    throw new IllegalArgumentException("unsupported query form: " + q.getClass());
                }
                respond(ex, 200, contentType, out.toByteArray());
            }
        } catch (Exception e) {
            String msg = e.getClass().getSimpleName() + ": " + e.getMessage() + "\n";
            try {
                respond(ex, 500, "text/plain", msg.getBytes(StandardCharsets.UTF_8));
            } catch (Exception ignored) {
                // the response cannot be delivered
            }
        }
    }

    /** Reads the query parameter from the query string (GET) or the body (POST). */
    private static String extractQuery(HttpExchange ex) throws Exception {
        if ("POST".equalsIgnoreCase(ex.getRequestMethod())) {
            String body = new String(ex.getRequestBody().readAllBytes(), StandardCharsets.UTF_8);
            String ct = ex.getRequestHeaders().getFirst("Content-Type");
            if (ct != null && ct.startsWith("application/sparql-query")) {
                return body;
            }
            return param(body, "query");
        }
        String rawQuery = ex.getRequestURI().getRawQuery();
        return rawQuery == null ? null : param(rawQuery, "query");
    }

    private static String param(String encoded, String name) {
        for (String pair : encoded.split("&")) {
            int i = pair.indexOf('=');
            if (i > 0 && pair.substring(0, i).equals(name)) {
                return URLDecoder.decode(pair.substring(i + 1), StandardCharsets.UTF_8);
            }
        }
        return null;
    }

    private static void respond(HttpExchange ex, int code, String contentType, byte[] body)
            throws java.io.IOException {
        ex.getResponseHeaders().set("Content-Type", contentType);
        ex.sendResponseHeaders(code, body.length);
        try (OutputStream os = ex.getResponseBody()) {
            os.write(body);
        }
    }
}
