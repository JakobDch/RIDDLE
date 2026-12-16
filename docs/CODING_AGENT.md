# Creation of the ontologies and mappings

For 41 of the 44 sources that are published as tables or files, the ontology
and the R2RML mapping were created with the coding agent Claude Code, which can
read files, run programs, query databases and retrieve web pages. For three
sources, ontology and mapping are adopted from published benchmarks: the
Norwegian petroleum register (`npd`), the timetable of the Madrid underground
(`gtfs`) and an insurance portfolio (`cwd`).

The documentation of the publisher describes all tables and columns for 29
sources and part of them for the other 15, e.g., only the fields of the GTFS
reference for the timetables. `sources/<source>/MODELING.md` describes the
modelling of each source.

## Steps

For each source, the coding agent worked in five steps.

1. It downloaded the files of the source from the publisher.
2. It determined the tables, the columns and example values of these files and
   read the documentation of the publisher, e.g., the layout file of Form
   EIA-860. For columns that the documentation does not describe, it used the
   column names and example values.
3. It created the relational database and loaded the files into it without
   changing the columns.
4. It looked on the web for an existing ontology of the domain, downloaded it
   and compared its classes and properties with the columns of the database. If
   the ontology describes the source, the ontology of the source reuses it and
   adds only the missing classes and properties. Otherwise, the coding agent
   wrote the ontology. For example, the ontology of the EU procurement notices
   reuses the eProcurement Ontology, whereas no ontology existed for the US
   Toxics Release Inventory.
5. It wrote the mapping. For 36 sources, the coding agent wrote each rule of
   the mapping itself. For five sources with many tables of the same structure,
   it wrote a program that generates the rules from the definitions of the
   tables. In both cases, every column of the database that contains data of
   the source is mapped, every value receives the datatype of its column, and
   the names of classes and properties are English, also for sources in other
   languages.

## Comparisons

After these steps, three comparisons were made for each source:

- the release of the publisher with the rows in the database,
- the columns of the database with the columns that the mapping uses,
- for every class and property of the mapping, the number of instances or
  triples that the endpoint returns with the number that an SQL query over the
  database returns.

For each difference, the missing data was loaded, the mapping was corrected or
the restriction was documented in `sources/<source>/README.md`. 21 sources
contain every record of the release, and 23 sources a documented part of it,
e.g., the records of two years.

## Terms

Of the classes and properties that the 41 mappings use, the coding agent
created 87 % itself for the tables and columns of the respective source. It
named each term after its table or column, in English and with abbreviations
written out, and took the description from the documentation of the publisher.

11 % are terms of existing domain ontologies, e.g., the eProcurement Ontology.
These terms were defined for other data. The first author therefore reviewed
every use of such a term in an ontology or a mapping against the definition of
the term.

The remaining 2 % are generic terms of general vocabularies, e.g.,
`rdfs:label`.
