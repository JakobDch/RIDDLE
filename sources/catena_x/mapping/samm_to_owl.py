# -*- coding: utf-8 -*-
"""Translates Catena-X SAMM aspect models into OWL 2 QL.

SAMM (Semantic Aspect Meta Model, Eclipse ESMF) is a Turtle meta-model of its
own, not OWL: `samm:Aspect` is not an `owl:Class`, `samm:Property` not an
`owl:ObjectProperty`, and the datatype hangs two indirections deep on the
characteristic:

    :SerialPart a samm:Aspect ;
       samm:properties ( :catenaXId :localIdentifiers ... ) .
    :localIdentifiers a samm:Property ;
       samm:characteristic :LocalIdentifierCharacteristic .
    :LocalIdentifierCharacteristic a samm-c:Set ;
       samm:dataType :KeyValueList .

Translation:
    samm:Aspect                     -> owl:Class
    samm:Entity                     -> owl:Class
    samm:Property with scalar type  -> owl:DatatypeProperty (+ rdfs:range)
    samm:Property with entity type  -> owl:ObjectProperty   (+ rdfs:range)
    samm:preferredName              -> rdfs:label
    samm:description                -> rdfs:comment
    samm-c:Set/List/SortedSet/
      Collection                    -> collection flag (for the rel. schema)

Not translated: samm:operations / samm:events (empty in all Catena-X models);
samm-c:Trait / samm-c:Constraint (value range restrictions, not expressible in
OWL 2 QL and ignored by Ontop); samm:exampleValue (no schema information).

rdfs:domain is not set: the same property (e.g. :catenaXId) occurs in many
aspects, and several rdfs:domain axioms are a conjunction in OWL. Class
membership is stated in the R2RML mapping instead.
"""
import collections
import json
import os
import re
import sys

from rdflib import Graph, Literal, Namespace, OWL, RDF, RDFS, URIRef, XSD

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

SAMM_META = "urn:samm:org.eclipse.esmf.samm:meta-model:2.1.0#"
SAMM_CHAR = "urn:samm:org.eclipse.esmf.samm:characteristic:2.1.0#"
SAMM_ENT = "urn:samm:org.eclipse.esmf.samm:entity:2.1.0#"

SAMM = Namespace(SAMM_META)
SAMMC = Namespace(SAMM_CHAR)

# Target namespace: the SAMM URNs are not dereferenceable, hence mapped to an
# HTTP base. urn:samm:io.catenax.serial_part:3.0.1#SerialPart
# becomes https://catenax.example.org/ontology/serial_part/3.0.1#SerialPart
BASE = "https://catenax.example.org/ontology"

COLLECTION_TYPES = {SAMMC.Set, SAMMC.List, SAMMC.SortedSet, SAMMC.Collection}


def urn_to_http(urn):
    """urn:samm:io.catenax.serial_part:3.0.1#SerialPart -> HTTP-IRI."""
    m = re.match(r"urn:samm:([^:]+):([^#]+)#(.*)$", str(urn))
    if not m:
        return None
    ns, version, term = m.groups()
    short = ns.replace("io.catenax.", "").replace(".", "/")
    return URIRef(f"{BASE}/{short}/{version}#{term}") if term else None


def rdf_list(g, head):
    """RDF collection -> Python list."""
    out = []
    cur = head
    while cur and cur != RDF.nil:
        out.extend(g.objects(cur, RDF.first))
        cur = next(g.objects(cur, RDF.rest), None)
    return out


def resolve_characteristic(g, char, depth=0):
    """Resolves a characteristic -> (datatype, is_collection, entity_or_None).

    SAMM nests: a collection points via samm:dataType to an entity, a trait
    via samm-c:baseCharacteristic to a further characteristic. The resolution
    follows these links down to the scalar type or the entity.
    """
    if depth > 6 or char is None:
        return None, False, None

    types = set(g.objects(char, RDF.type))
    is_coll = bool(types & COLLECTION_TYPES)

    # trait: pass through to the base characteristic (ignore constraints)
    for base in g.objects(char, SAMMC.baseCharacteristic):
        dt, coll, ent = resolve_characteristic(g, base, depth + 1)
        return dt, is_coll or coll, ent

    for dt in g.objects(char, SAMM.dataType):
        # does the dataType point to an entity or to an XSD type?
        if (dt, RDF.type, SAMM.Entity) in g or (dt, RDF.type, SAMM_ENT) in g:
            return None, is_coll, dt
        if str(dt).startswith(str(XSD)):
            return dt, is_coll, None
        # nested characteristic
        sub_types = set(g.objects(dt, RDF.type))
        if sub_types & ({SAMM.Characteristic} | COLLECTION_TYPES):
            sdt, scoll, sent = resolve_characteristic(g, dt, depth + 1)
            return sdt, is_coll or scoll, sent
        # dataType that is neither XSD nor a known entity -> treat as entity
        return None, is_coll, dt

    return None, is_coll, None


def convert(paths, out_ttl, out_json=None):
    """Translates SAMM files into OWL and writes a structure description."""
    src = Graph()
    for p in paths:
        src.parse(p, format="turtle")

    owl_g = Graph()
    owl_g.bind("owl", OWL)
    owl_g.bind("rdfs", RDFS)
    owl_g.bind("xsd", XSD)

    struct = {"aspects": {}, "entities": {}}
    n_cls = n_dp = n_op = 0

    # classes: aspects and entities
    classes = set()
    for kind in (SAMM.Aspect, SAMM.Entity):
        for s in src.subjects(RDF.type, kind):
            iri = urn_to_http(s)
            if iri is None:
                continue
            classes.add(s)
            owl_g.add((iri, RDF.type, OWL.Class))
            for lbl in src.objects(s, SAMM.preferredName):
                owl_g.add((iri, RDFS.label, lbl))
            for cm in src.objects(s, SAMM.description):
                owl_g.add((iri, RDFS.comment, cm))
            n_cls += 1

    # properties per class
    for cls in sorted(classes, key=str):
        cls_iri = urn_to_http(cls)
        is_aspect = (cls, RDF.type, SAMM.Aspect) in src
        entry = {"iri": str(cls_iri), "properties": []}

        for plist in src.objects(cls, SAMM.properties):
            for prop in rdf_list(src, plist):
                # samm:optional / samm:notInPayload are blank nodes with
                # samm:property inside -- unwrap.
                real = prop
                optional = False
                if not isinstance(prop, URIRef):
                    inner = list(src.objects(prop, SAMM.property))
                    if not inner:
                        continue
                    real = inner[0]
                    optional = bool(list(src.objects(prop, SAMM.optional)))

                p_iri = urn_to_http(real)
                if p_iri is None:
                    continue

                char = next(src.objects(real, SAMM.characteristic), None)
                dtype, is_coll, entity = resolve_characteristic(src, char)

                if entity is not None:
                    ent_iri = urn_to_http(entity)
                    owl_g.add((p_iri, RDF.type, OWL.ObjectProperty))
                    if ent_iri:
                        owl_g.add((p_iri, RDFS.range, ent_iri))
                    n_op += 1
                    kind = "object"
                else:
                    owl_g.add((p_iri, RDF.type, OWL.DatatypeProperty))
                    owl_g.add((p_iri, RDFS.range, dtype or XSD.string))
                    n_dp += 1
                    kind = "data"

                # no rdfs:domain, see module docstring
                for lbl in src.objects(real, SAMM.preferredName):
                    owl_g.add((p_iri, RDFS.label, lbl))
                for cm in src.objects(real, SAMM.description):
                    owl_g.add((p_iri, RDFS.comment, cm))

                entry["properties"].append({
                    "iri": str(p_iri),
                    "name": str(real).split("#")[-1],
                    "kind": kind,
                    "datatype": str(dtype) if dtype else None,
                    "entity": str(urn_to_http(entity)) if entity is not None else None,
                    "collection": is_coll,
                    "optional": optional,
                })

        bucket = "aspects" if is_aspect else "entities"
        struct[bucket][str(cls).split("#")[-1]] = entry

    owl_g.serialize(destination=out_ttl, format="turtle")
    if out_json:
        with open(out_json, "w", encoding="utf-8") as f:
            json.dump(struct, f, indent=2, ensure_ascii=False)

    print(f"   {n_cls} classes, {n_dp} Datatype-, {n_op} ObjectProperties "
          f"-> {os.path.basename(out_ttl)}")
    return owl_g, struct


if __name__ == "__main__":
    if len(sys.argv) < 3:
        raise SystemExit("Usage: samm_to_owl.py <out.ttl> <model.ttl> [...]")
    convert(sys.argv[2:], sys.argv[1],
            os.path.splitext(sys.argv[1])[0] + "_structure.json")
