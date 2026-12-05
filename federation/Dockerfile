# FedX federation endpoint of RIDDLE (port 8080 in the container, 18190 on the host).
# Built on the RDF4J 6.0.0 image: FedXServer.java is compiled against the libraries of its
# rdf4j-server web application and runs with the same libraries.
FROM eclipse/rdf4j-workbench@sha256:53fe2ececc9e04d859bf09069ad40ee152f452b8792951249bcc7e7892f1d7fc
USER root
WORKDIR /work
RUN mkdir -p /tmp/war lib classes && cd /tmp/war && jar xf /usr/local/tomcat/webapps/rdf4j-server.war \
    && cp WEB-INF/lib/*.jar /work/lib/ && rm -rf /tmp/war
COPY FedXServer.java logback.xml members.txt /work/
RUN javac -cp "/work/lib/*" -d /work/classes /work/FedXServer.java && cp /work/logback.xml /work/classes/
EXPOSE 8080
ENTRYPOINT []
CMD ["sh", "-c", "java -Xmx20g -Dorg.slf4j.simpleLogger.defaultLogLevel=warn -cp '/work/classes:/work/lib/*' FedXServer /work/members.txt 8080"]
