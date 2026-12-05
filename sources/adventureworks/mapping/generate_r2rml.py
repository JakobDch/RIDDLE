# -*- coding: utf-8 -*-
"""Generates the R2RML mapping for AdventureWorks.

The assignment table -> class and column -> property for the 70 tables and 708
columns is kept here as data, and the Turtle is generated from it. Every
rr:column gets an rr:datatype read from information_schema (Ontop requires it,
and the type then matches the ontology). All names are quoted, because the five
schemas contain columns named like SQL keywords (`class`, `status`, `size`,
`comment`, `name`).
"""
import os
import sys

import psycopg2

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

DSN = dict(host="127.0.0.1", port=55432, dbname="adventureworks",
           user="riddle", password="riddle")
BASE = "https://adventureworks.example.org/data"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                   "adventureworks.r2rml.ttl")

# table -> (class, IRI segment, key columns)
TABLES = {
    # person
    # person, vendor, store, employee and salesperson share the
    # businessentityid and are the same entity in different roles, so they
    # share the IRI segment "businessentity"; with separate segments Person 1
    # and Vendor 1 would be two different resources and
    # `?x a aw:BusinessEntity` would count 41,861 (the sum of all role tables:
    # 20777+19972+104+701+290+17) instead of 20,777.
    "person.businessentity":     ("BusinessEntity", "businessentity", ["businessentityid"]),
    "person.person":             ("Person", "businessentity", ["businessentityid"]),
    "person.address":            ("Address", "address", ["addressid"]),
    "person.addresstype":        ("AddressType", "addresstype", ["addresstypeid"]),
    "person.stateprovince":      ("StateProvince", "stateprovince", ["stateprovinceid"]),
    "person.countryregion":      ("CountryRegion", "countryregion", ["countryregioncode"]),
    "person.contacttype":        ("ContactType", "contacttype", ["contacttypeid"]),
    "person.phonenumbertype":    ("PhoneNumberType", "phonenumbertype", ["phonenumbertypeid"]),
    # Link tables with an attribute of their own (address
    # type, contact type) are reified.
    "person.businessentityaddress": ("BusinessEntityAddress", "beaddress",
                                     ["businessentityid", "addressid", "addresstypeid"]),
    "person.businessentitycontact": ("BusinessEntityContact", "becontact",
                                     ["businessentityid", "personid", "contacttypeid"]),
    # humanresources
    "humanresources.employee":   ("Employee", "businessentity", ["businessentityid"]),
    "humanresources.department": ("Department", "department", ["departmentid"]),
    "humanresources.shift":      ("Shift", "shift", ["shiftid"]),
    "humanresources.employeedepartmenthistory":
        ("EmployeeDepartmentAssignment", "deptassignment",
         ["businessentityid", "departmentid", "shiftid", "startdate"]),
    "humanresources.employeepayhistory":
        ("PayHistoryEntry", "payhistory", ["businessentityid", "ratechangedate"]),
    "humanresources.jobcandidate": ("JobCandidate", "jobcandidate", ["jobcandidateid"]),
    # production
    "production.product":            ("Product", "product", ["productid"]),
    "production.productcategory":    ("ProductCategory", "productcategory", ["productcategoryid"]),
    "production.productsubcategory": ("ProductSubcategory", "productsubcategory", ["productsubcategoryid"]),
    "production.productmodel":       ("ProductModel", "productmodel", ["productmodelid"]),
    "production.productdescription": ("ProductDescription", "productdescription", ["productdescriptionid"]),
    "production.culture":            ("Culture", "culture", ["cultureid"]),
    "production.billofmaterials":    ("BillOfMaterialsEntry", "bom", ["billofmaterialsid"]),
    "production.workorder":          ("WorkOrder", "workorder", ["workorderid"]),
    "production.workorderrouting":   ("WorkOrderRouting", "workorderrouting",
                                      ["workorderid", "productid", "operationsequence"]),
    "production.location":           ("Location", "location", ["locationid"]),
    "production.productinventory":   ("ProductInventory", "inventory", ["productid", "locationid"]),
    "production.transactionhistory": ("TransactionHistoryEntry", "transaction", ["transactionid"]),
    # The archive holds the older part of the same history
    # (transactionid 1..89253, live table from 100000 on, disjoint) -> same
    # class and IRI segment.
    "production.transactionhistoryarchive": ("TransactionHistoryEntry", "transaction", ["transactionid"]),
    "production.productreview":      ("ProductReview", "productreview", ["productreviewid"]),
    "production.scrapreason":        ("ScrapReason", "scrapreason", ["scrapreasonid"]),
    "production.unitmeasure":        ("UnitMeasure", "unitmeasure", ["unitmeasurecode"]),
    "production.productcosthistory": ("ProductCostHistoryEntry", "costhistory",
                                      ["productid", "startdate"]),
    "production.productlistpricehistory": ("ProductListPriceHistoryEntry", "pricehistory",
                                           ["productid", "startdate"]),
    # purchasing
    "purchasing.vendor":              ("Vendor", "businessentity", ["businessentityid"]),
    "purchasing.purchaseorderheader": ("PurchaseOrder", "purchaseorder", ["purchaseorderid"]),
    "purchasing.purchaseorderdetail": ("PurchaseOrderLine", "purchaseorderline",
                                       ["purchaseorderdetailid"]),
    "purchasing.productvendor":       ("ProductVendor", "productvendor",
                                       ["productid", "businessentityid"]),
    "purchasing.shipmethod":          ("ShipMethod", "shipmethod", ["shipmethodid"]),
    # sales
    "sales.salesorderheader":  ("SalesOrder", "salesorder", ["salesorderid"]),
    "sales.salesorderdetail":  ("SalesOrderLine", "salesorderline", ["salesorderdetailid"]),
    "sales.customer":          ("Customer", "customer", ["customerid"]),
    "sales.store":             ("Store", "businessentity", ["businessentityid"]),
    "sales.salesperson":       ("SalesPerson", "businessentity", ["businessentityid"]),
    "sales.salesterritory":    ("SalesTerritory", "territory", ["territoryid"]),
    "sales.salesterritoryhistory": ("SalesTerritoryAssignment", "territoryassignment",
                                    ["businessentityid", "territoryid", "startdate"]),
    "sales.salespersonquotahistory": ("SalesQuotaHistoryEntry", "quotahistory",
                                      ["businessentityid", "quotadate"]),
    "sales.salesreason":       ("SalesReason", "salesreason", ["salesreasonid"]),
    "sales.specialoffer":      ("SpecialOffer", "specialoffer", ["specialofferid"]),
    "sales.creditcard":        ("CreditCard", "creditcard", ["creditcardid"]),
    "sales.currency":          ("Currency", "currency", ["currencycode"]),
    "sales.currencyrate":      ("CurrencyRate", "currencyrate", ["currencyrateid"]),
    "sales.salestaxrate":      ("SalesTaxRate", "salestaxrate", ["salestaxrateid"]),
    "sales.shoppingcartitem":  ("ShoppingCartItem", "cartitem", ["shoppingcartitemid"]),
}

# column -> DatatypeProperty (per table; "*" applies across tables)
DATA_PROPS = {
    "*": {
        "name": "hasName",
        "description": "hasDescription",
        "comment": "hasComment",
        "modifieddate": "hasModifiedDate",
        "startdate": "hasStartDate",
        "enddate": "hasEndDate",
        "orderdate": "hasOrderDate",
        "duedate": "hasDueDate",
        "shipdate": "hasShipDate",
        "listprice": "hasListPrice",
        "standardcost": "hasStandardCost",
        "unitprice": "hasUnitPrice",
        "orderqty": "hasOrderQuantity",
        "linetotal": "hasLineTotal",
        "subtotal": "hasSubTotal",
        "taxamt": "hasTaxAmount",
        "freight": "hasFreight",
        "totaldue": "hasTotalDue",
        "status": "hasStatus",
        "accountnumber": "hasAccountNumber",
        "quantity": "hasQuantity",
        "city": "hasCity",
        "postalcode": "hasPostalCode",
        "salesytd": "hasSalesYTD",
        "saleslastyear": "hasSalesLastYear",
        "salesquota": "hasSalesQuota",
        "revisionnumber": "hasRevisionNumber",
    },
    # table-specific columns
    "humanresources.department": {"groupname": "hasGroupName"},
    "humanresources.shift": {"starttime": "hasStartTime", "endtime": "hasEndTime"},
    "person.stateprovince": {"stateprovincecode": "hasStateCode",
                             "isonlystateprovinceflag": "isOnlyStateProvince"},
    "production.productreview": {"rating": "hasRating", "reviewername": "hasReviewerName",
                                 "reviewdate": "hasReviewDate",
                                 "emailaddress": "hasReviewerEmail",
                                 "comments": "hasComment"},
    "production.transactionhistory": {"transactiontype": "hasTransactionType",
                                      "transactiondate": "hasTransactionDate",
                                      "referenceorderid": "hasReferenceOrderId",
                                      "referenceorderlineid": "hasReferenceOrderLineId",
                                      "actualcost": "hasActualCost"},
    "production.transactionhistoryarchive": {"transactiontype": "hasTransactionType",
                                             "transactiondate": "hasTransactionDate",
                                             "referenceorderid": "hasReferenceOrderId",
                                             "referenceorderlineid": "hasReferenceOrderLineId",
                                             "actualcost": "hasActualCost"},
    "purchasing.purchaseorderdetail": {"receivedqty": "hasReceivedQty",
                                       "rejectedqty": "hasRejectedQty"},
    "purchasing.shipmethod": {"shipbase": "hasShipBase", "shiprate": "hasShipRate"},
    "sales.salesreason": {"reasontype": "hasReasonType"},
    "sales.salestaxrate": {"taxrate": "hasTaxRate", "taxtype": "hasTaxType"},
    "sales.shoppingcartitem": {"shoppingcartid": "hasShoppingCartId",
                               "datecreated": "hasDateCreated"},
    "sales.specialoffer": {"discountpct": "hasDiscountPct", "type": "hasOfferType",
                           "category": "hasOfferCategory", "minqty": "hasMinQty",
                           "maxqty": "hasMaxQty"},
    "person.person": {
        "firstname": "hasFirstName", "middlename": "hasMiddleName",
        "lastname": "hasLastName", "persontype": "hasPersonType",
        "title": "hasTitle", "suffix": "hasSuffix",
        "emailpromotion": "hasEmailPromotion",
    },
    "humanresources.employee": {
        "jobtitle": "hasJobTitle", "birthdate": "hasBirthDate",
        "hiredate": "hasHireDate", "gender": "hasGender",
        "maritalstatus": "hasMaritalStatus", "vacationhours": "hasVacationHours",
        "sickleavehours": "hasSickLeaveHours", "salariedflag": "isSalaried",
        "nationalidnumber": "hasNumber",
        "loginid": "hasLoginId", "organizationnode": "hasOrganizationNode",
    },
    "humanresources.employeepayhistory": {
        "rate": "hasPayRate", "payfrequency": "hasPayFrequency",
    },
    "production.product": {
        "productnumber": "hasNumber", "color": "hasColor", "size": "hasSize",
        "weight": "hasWeight", "productline": "hasProductLine",
        "class": "hasProductClass", "style": "hasStyle", "makeflag": "isManufactured",
        "safetystocklevel": "hasSafetyStockLevel", "reorderpoint": "hasReorderPoint",
        "daystomanufacture": "hasDaysToManufacture",
        "finishedgoodsflag": "isFinishedGood",
        "sellstartdate": "hasSellStartDate", "sellenddate": "hasSellEndDate",
        "discontinueddate": "hasDiscontinuedDate",
    },
    "production.billofmaterials": {
        "bomlevel": "hasBOMLevel", "perassemblyqty": "hasPerAssemblyQty",
    },
    "production.workorder": {
        "orderqty": "hasOrderQty", "stockedqty": "hasStockedQty",
        "scrappedqty": "hasScrappedQty",
    },
    "production.workorderrouting": {
        "operationsequence": "hasOperationSequence", "actualcost": "hasActualCost",
        "actualresourcehrs": "hasActualResourceHrs",
        "plannedcost": "hasPlannedCost",
        "scheduledstartdate": "hasScheduledStartDate",
        "scheduledenddate": "hasScheduledEndDate",
        "actualstartdate": "hasActualStartDate", "actualenddate": "hasActualEndDate",
    },
    "production.productinventory": {"shelf": "hasShelf", "bin": "hasBin"},
    "production.location": {"costrate": "hasCostRate", "availability": "hasAvailability"},
    "purchasing.vendor": {
        "creditrating": "hasCreditRating", "preferredvendorstatus": "isPreferredVendor",
        "activeflag": "isActiveVendor", "accountnumber": "hasAccountNumber",
        "purchasingwebserviceurl": "hasWebServiceUrl",
    },
    "purchasing.productvendor": {"averageleadtime": "hasAverageLeadTime",
                                 "standardprice": "hasStandardPrice",
                                 "lastreceiptcost": "hasLastReceiptCost",
                                 "lastreceiptdate": "hasLastReceiptDate",
                                 "minorderqty": "hasMinOrderQty",
                                 "maxorderqty": "hasMaxOrderQty",
                                 "onorderqty": "hasOnOrderQty"},
    "sales.salesorderheader": {"onlineorderflag": "isOnlineOrder",
                               "purchaseordernumber": "hasPurchaseOrderNumber",
                               "creditcardapprovalcode": "hasCreditCardApprovalCode"},
    "sales.salesorderdetail": {"unitpricediscount": "hasUnitPriceDiscount",
                               "carriertrackingnumber": "hasCarrierTrackingNumber"},
    "sales.salesperson": {"bonus": "hasBonus", "commissionpct": "hasCommissionPct"},
    "sales.salesterritory": {"group": "hasTerritoryGroup", "countryregioncode": "hasCountryCode"},
    "sales.currencyrate": {"averagerate": "hasExchangeRate",
                           "endofdayrate": "hasEndOfDayRate",
                           "currencyratedate": "hasCurrencyRateDate"},
    "sales.creditcard": {"cardtype": "hasCardType", "cardnumber": "hasCardNumber",
                         "expmonth": "hasExpMonth", "expyear": "hasExpYear"},
    "person.address": {"addressline1": "hasAddressLine1", "addressline2": "hasAddressLine2"},
    "person.countryregion": {"countryregioncode": "hasCountryCode"},
}

# column -> (ObjectProperty, target IRI segment)
OBJ_PROPS = {
    "*": {
        "productid": ("hasProduct", "product"),
        "locationid": ("hasLocation", "location"),
        "territoryid": ("hasTerritory", "territory"),
        "shipmethodid": ("hasShipMethod", "shipmethod"),
        "scrapreasonid": ("hasScrapReason", "scrapreason"),
        "departmentid": ("hasDepartment", "department"),
        "shiftid": ("hasShift", "shift"),
        "customerid": ("hasCustomer", "customer"),
        "creditcardid": ("hasCreditCard", "creditcard"),
        "specialofferid": ("hasSpecialOffer", "specialoffer"),
        "stateprovinceid": ("hasStateProvince", "stateprovince"),
        "countryregioncode": ("hasCountryRegion", "countryregion"),
        "addresstypeid": ("hasAddressType", "addresstype"),
        "contacttypeid": ("hasContactType", "contacttype"),
    },
    "humanresources.employee":        {"businessentityid": ("hasBusinessEntity", "businessentity")},
    "purchasing.vendor":              {"businessentityid": ("hasBusinessEntity", "businessentity")},
    "person.person":                  {"businessentityid": ("hasBusinessEntity", "businessentity")},
    "sales.salesperson":              {"businessentityid": ("hasEmployee", "businessentity")},
    "humanresources.employeedepartmenthistory":
                                      {"businessentityid": ("hasEmployee", "businessentity")},
    "humanresources.employeepayhistory": {"businessentityid": ("hasEmployee", "businessentity")},
    "sales.salesterritoryhistory":    {"businessentityid": ("hasSalesPerson", "businessentity")},
    "sales.salespersonquotahistory":  {"businessentityid": ("hasSalesPerson", "businessentity")},
    # Link tables (reified), store -> sales person,
    # job candidate -> employee, product units, order -> currency rate
    "person.businessentityaddress":   {"businessentityid": ("hasBusinessEntity", "businessentity"),
                                       "addressid": ("hasAddress", "address")},
    "person.businessentitycontact":   {"businessentityid": ("hasBusinessEntity", "businessentity"),
                                       "personid": ("hasPerson", "businessentity")},
    "sales.store":                    {"businessentityid": ("hasBusinessEntity", "businessentity"),
                                       "salespersonid": ("hasSalesPerson", "businessentity")},
    "humanresources.jobcandidate":    {"businessentityid": ("hasEmployee", "businessentity")},
    "sales.customer":                 {"personid": ("hasPerson", "businessentity"),
                                       "storeid": ("hasStore", "businessentity")},
    "purchasing.productvendor":       {"businessentityid": ("hasVendor", "businessentity"),
                                       "unitmeasurecode": ("hasUnitMeasure", "unitmeasure")},
    "purchasing.purchaseorderheader": {"vendorid": ("hasVendor", "businessentity"),
                                       "employeeid": ("hasEmployee", "businessentity")},
    "purchasing.purchaseorderdetail": {"purchaseorderid": ("belongsToPurchaseOrder", "purchaseorder")},
    "production.product":             {"productsubcategoryid": ("hasSubcategory", "productsubcategory"),
                                       "productmodelid": ("hasModel", "productmodel"),
                                       "sizeunitmeasurecode": ("hasSizeUnitMeasure", "unitmeasure"),
                                       "weightunitmeasurecode": ("hasWeightUnitMeasure", "unitmeasure")},
    "production.productsubcategory":  {"productcategoryid": ("hasCategory", "productcategory")},
    "production.billofmaterials":     {"componentid": ("hasComponent", "product"),
                                       "productassemblyid": ("hasAssembly", "product"),
                                       "unitmeasurecode": ("hasUnitMeasure", "unitmeasure")},
    "production.workorderrouting":    {"workorderid": ("belongsToWorkOrder", "workorder")},
    "sales.salesorderdetail":         {"salesorderid": ("belongsToOrder", "salesorder")},
    "sales.salesorderheader":         {"salespersonid": ("hasSalesPerson", "businessentity"),
                                       "billtoaddressid": ("billToAddress", "address"),
                                       "shiptoaddressid": ("shipToAddress", "address"),
                                       "currencyrateid": ("hasCurrencyRate", "currencyrate")},
    "sales.currencyrate":             {"fromcurrencycode": ("hasCurrency", "currency"),
                                       "tocurrencycode": ("hasToCurrency", "currency")},
}

# Link tables without a class of their own: their rows
# attach properties to an existing subject.
#   table -> (subject segment, subject key columns,
#             {column: DatatypeProperty}, {column: (ObjectProperty, target segment)})
ATTACH = {
    "person.emailaddress": ("businessentity", ["businessentityid"],
                            {"emailaddress": "hasEmailAddress"}, {}),
    "person.personphone": ("businessentity", ["businessentityid"],
                           {"phonenumber": "hasPhoneNumber"},
                           {"phonenumbertypeid": ("hasPhoneNumberType", "phonenumbertype")}),
    "sales.personcreditcard": ("businessentity", ["businessentityid"], {},
                               {"creditcardid": ("hasCreditCard", "creditcard")}),
    "sales.countryregioncurrency": ("countryregion", ["countryregioncode"], {},
                                    {"currencycode": ("hasCurrency", "currency")}),
    "sales.salesorderheadersalesreason": ("salesorder", ["salesorderid"], {},
                                          {"salesreasonid": ("hasSalesReason", "salesreason")}),
    "sales.specialofferproduct": ("specialoffer", ["specialofferid"], {},
                                  {"productid": ("hasProduct", "product")}),
    # productdescriptionid is unique in this table (762 rows, 762 descriptions)
    "production.productmodelproductdescriptionculture":
        ("productdescription", ["productdescriptionid"], {},
         {"productmodelid": ("describesProductModel", "productmodel"),
          "cultureid": ("hasCulture", "culture")}),
}

# Hand-written TriplesMaps over SQL views: readable labels
# for integer status codes; the computed columns of the original SQL Server
# schema that the Postgres port drops (LineTotal, StockedQty, TotalDue of
# purchase orders), computed with the formulas documented in the
# AdventureWorks install script; and the employee hierarchy
# (organizationnode is a materialised path such as /1/1/2/; the manager holds
# the parent path).
#   (TriplesMap name, subject segment, key columns, property, xsd type,
#    SQL returning the key columns and a column "v")
SQL_MAPS = [
    # The two business identifiers among the computed columns (formulas as
    # commented in the AdventureWorks install script; dbo.ufnLeadingZeros pads
    # to 8 digits). The cast to the domain type of vendor/order account numbers
    # is needed: with text here, Ontop fails on every query touching
    # hasAccountNumber ("unique and known DB term type").
    ("CustomerAccountNumber", "customer", ["customerid"], "hasAccountNumber", "xsd:string", """
      SELECT customerid,
             CAST('AW' || lpad(customerid::text, 8, '0') AS "AccountNumber") AS v
      FROM sales.customer"""),
    ("SalesOrderNumber", "salesorder", ["salesorderid"], "hasSalesOrderNumber", "xsd:string", """
      SELECT salesorderid, 'SO' || salesorderid::text AS v
      FROM sales.salesorderheader"""),
    ("SalesOrderLineTotal", "salesorderline", ["salesorderdetailid"], "hasLineTotal", "xsd:decimal", """
      SELECT salesorderdetailid,
             unitprice * (1.0 - unitpricediscount) * orderqty AS v
      FROM sales.salesorderdetail"""),
    ("PurchaseOrderLineTotal", "purchaseorderline", ["purchaseorderdetailid"], "hasLineTotal", "xsd:decimal", """
      SELECT purchaseorderdetailid, orderqty * unitprice AS v
      FROM purchasing.purchaseorderdetail"""),
    ("PurchaseOrderLineStockedQty", "purchaseorderline", ["purchaseorderdetailid"], "hasStockedQty", "xsd:decimal", """
      SELECT purchaseorderdetailid, receivedqty - rejectedqty AS v
      FROM purchasing.purchaseorderdetail"""),
    ("WorkOrderStockedQty", "workorder", ["workorderid"], "hasStockedQty", "xsd:decimal", """
      SELECT workorderid, CAST(orderqty - scrappedqty AS NUMERIC) AS v
      FROM production.workorder"""),
    ("PurchaseOrderTotalDue", "purchaseorder", ["purchaseorderid"], "hasTotalDue", "xsd:decimal", """
      SELECT purchaseorderid, subtotal + taxamt + freight AS v
      FROM purchasing.purchaseorderheader"""),
    ("SalesOrderStatusLabel", "salesorder", ["salesorderid"], "hasStatusLabel", "xsd:string", """
      SELECT salesorderid,
             CASE status WHEN 1 THEN 'In process' WHEN 2 THEN 'Approved'
                         WHEN 3 THEN 'Backordered' WHEN 4 THEN 'Rejected'
                         WHEN 5 THEN 'Shipped' WHEN 6 THEN 'Cancelled' END AS v
      FROM sales.salesorderheader"""),
    ("PurchaseOrderStatusLabel", "purchaseorder", ["purchaseorderid"], "hasStatusLabel", "xsd:string", """
      SELECT purchaseorderid,
             CASE status WHEN 1 THEN 'Pending' WHEN 2 THEN 'Approved'
                         WHEN 3 THEN 'Rejected' WHEN 4 THEN 'Complete' END AS v
      FROM purchasing.purchaseorderheader"""),
]

# Person, employee, vendor, store and sales person share the subject
# businessentity/id/{id}. With a modifieddate from each of them, Ontop 5.4
# under-counts untyped aggregates (COUNT {?s aw:hasModifiedDate ?o} = 629,404
# instead of 650,471), and one entity would carry up to six unrelated
# row-maintenance dates. Only person.businessentity keeps it.
SKIP_COLS = {(t, "modifieddate") for t in (
    "person.person", "humanresources.employee", "purchasing.vendor",
    "sales.store", "sales.salesperson")}

REPORTS_TO = (
    '<#EmployeeReportsTo> a rr:TriplesMap ;\n'
    '  rr:logicalTable [ rr:sqlQuery """\n'
    '      SELECT e.businessentityid AS employee_id, m.businessentityid AS manager_id\n'
    '      FROM humanresources.employee e\n'
    '      JOIN humanresources.employee m\n'
    "        ON m.organizationnode = regexp_replace(e.organizationnode, '[^/]+/$', '')\n"
    "      WHERE e.organizationnode <> '/'\n"
    '  """ ] ;\n'
    '  rr:subjectMap [ rr:template "BASE/businessentity/id/{employee_id}" ] ;\n'
    '  rr:predicateObjectMap [ rr:predicate org:reportsTo ;\n'
    '      rr:objectMap [ rr:template "BASE/businessentity/id/{manager_id}" ] ] .\n'
)

XSD = {
    "integer": "xsd:integer", "smallint": "xsd:integer", "bigint": "xsd:integer",
    "numeric": "xsd:decimal", "money": "xsd:decimal", "real": "xsd:decimal",
    "double precision": "xsd:decimal",
    "boolean": "xsd:boolean",
    "date": "xsd:date",
    "time without time zone": "xsd:time",
    "timestamp without time zone": "xsd:dateTime",
    "timestamp with time zone": "xsd:dateTime",
}


def xsd_for(sql_type):
    """Ontop needs rr:datatype everywhere; the default is string."""
    return XSD.get(sql_type, "xsd:string")


def check_prefix_collisions():
    """Warns if one IRI segment is a prefix of another.

    Ontop matches subject templates by prefix. Without a separator,
    `.../address/{id}` would also capture `.../addresstype/1`, so `aw:Address`
    would also count the six AddressType IRIs. This schema has 12 such pairs
    (product/productmodel, salesorder/salesorderline,
    workorder/workorderrouting, ...).

    The separator "/id/" before the key makes the templates prefix-free:
    `.../address/id/1` vs `.../addresstype/id/1`.
    """
    segs = sorted({seg for _, seg, _ in TABLES.values()})
    bad = [(a, b) for a in segs for b in segs if a != b and b.startswith(a)]
    if bad:
        print(f"   [i] {len(bad)} prefix pairs (defused by the /id/ separator):")
        for a, b in bad[:4]:
            print(f"       {a} < {b}")
    return bad


def main():
    conn = psycopg2.connect(**DSN)
    cur = conn.cursor()

    check_prefix_collisions()

    out = ["""@prefix rr:    <http://www.w3.org/ns/r2rml#> .
@prefix xsd:   <http://www.w3.org/2001/XMLSchema#> .
@prefix aw:    <https://adventureworks.example.org/ontology#> .
@prefix org:   <http://www.w3.org/ns/org#> .

# AdventureWorks R2RML, generated by generate_r2rml.py (do not edit by hand)
#
# Every rr:column carries an explicit rr:datatype, read from information_schema
# (not guessed) -- otherwise UnknownDatatypeException or
# MappingOntologyMismatchException in Ontop.
#
# Table and column names are quoted: AdventureWorks uses five schemas
# and columns named like SQL keywords (class, size, status, comment, name).
#
# Not mapped: rowguid (internal GUID) everywhere;
# XML documents (person.additionalcontactinfo/demographics,
# store.demographics, productmodel.catalogdescription/instructions,
# jobcandidate.resume); binary content and its link tables (productphoto,
# productproductphoto, illustration, productmodelillustration, document,
# productdocument, address.spatiallocation); person.password (hash/salt);
# constant columns (person.namestyle all false, employee.currentflag all
# true, salesterritory.costytd/costlastyear all 0); modifieddate of person,
# employee, vendor, store and salesperson (shared subject businessentity,
# only person.businessentity.modifieddate is kept); the computed levels
# employee.organizationlevel and document.documentlevel (dropped by the port,
# derivable from the hierarchy path).
"""]

    n_maps = n_dp = n_op = 0
    used_names = set()
    for table, (cls, seg, keys) in sorted(TABLES.items()):
        schema, tname = table.split(".")
        cur.execute("""SELECT column_name, data_type FROM information_schema.columns
                       WHERE table_schema=%s AND table_name=%s ORDER BY ordinal_position""",
                    (schema, tname))
        cols = cur.fetchall()
        if not cols:
            print(f"   [SKIP] {table} — not found")
            continue

        colnames = {c for c, _ in cols}
        for k in keys:
            if k not in colnames:
                print(f"   [WARN] {table}: key column {k} missing")

        tmpl = "/".join("{" + k + "}" for k in keys)
        name = f"{cls}_{seg}"
        if name in used_names:      # two tables, same class (live + archive)
            name = f"{name}_{tname}"
        used_names.add(name)
        m = [f'<#{name}> a rr:TriplesMap ;',
             f'  rr:logicalTable [ rr:tableName "\\"{schema}\\".\\"{tname}\\"" ] ;',
             f'  rr:subjectMap [ rr:template "{BASE}/{seg}/id/{tmpl}" ;',
             f'                  rr:class aw:{cls} ] ;']

        dmap = dict(DATA_PROPS.get("*", {}))
        dmap.update(DATA_PROPS.get(table, {}))
        omap = dict(OBJ_PROPS.get("*", {}))
        omap.update(OBJ_PROPS.get(table, {}))

        for col, sqltype in cols:
            if (table, col) in SKIP_COLS:
                continue
            if col in omap:
                prop, target = omap[col]
                # Suppress self-references: the "*" rules apply globally, so
                # e.g. person.addresstype would get an aw:hasAddressType pointing
                # to itself via its own PK column `addresstypeid`. Since
                # hasAddressType has rdfs:domain aw:Address, every AddressType
                # would then be inferred as Address (19,620 instead of 19,614).
                if target == seg and col in keys:
                    continue
                m.append(f'  rr:predicateObjectMap [ rr:predicate aw:{prop} ;')
                m.append(f'      rr:objectMap [ rr:template "{BASE}/{target}/id/{{{col}}}" ] ] ;')
                n_op += 1
            elif col in dmap:
                m.append(f'  rr:predicateObjectMap [ rr:predicate aw:{dmap[col]} ;')
                m.append(f'      rr:objectMap [ rr:column "{col}" ; rr:datatype {xsd_for(sqltype)} ] ] ;')
                n_dp += 1

        m[-1] = m[-1].rstrip(" ;") + " ."
        out.append("\n".join(m) + "\n")
        n_maps += 1

    # link tables attached to existing subjects
    for table, (seg, keys, dprops, oprops) in sorted(ATTACH.items()):
        schema, tname = table.split(".")
        cur.execute("""SELECT column_name, data_type FROM information_schema.columns
                       WHERE table_schema=%s AND table_name=%s""", (schema, tname))
        types = dict(cur.fetchall())
        tmpl = "/".join("{" + k + "}" for k in keys)
        m = [f'<#Link_{tname}> a rr:TriplesMap ;',
             f'  rr:logicalTable [ rr:tableName "\\"{schema}\\".\\"{tname}\\"" ] ;',
             f'  rr:subjectMap [ rr:template "{BASE}/{seg}/id/{tmpl}" ] ;']
        for col, prop in dprops.items():
            m.append(f'  rr:predicateObjectMap [ rr:predicate aw:{prop} ;')
            m.append(f'      rr:objectMap [ rr:column "{col}" ; rr:datatype {xsd_for(types[col])} ] ] ;')
            n_dp += 1
        for col, (prop, target) in oprops.items():
            m.append(f'  rr:predicateObjectMap [ rr:predicate aw:{prop} ;')
            m.append(f'      rr:objectMap [ rr:template "{BASE}/{target}/id/{{{col}}}" ] ] ;')
            n_op += 1
        m[-1] = m[-1].rstrip(" ;") + " ."
        out.append("\n".join(m) + "\n")
        n_maps += 1

    # hand-written views
    for name, seg, keys, prop, dtype, sqlq in SQL_MAPS:
        tmpl = "/".join("{" + k + "}" for k in keys)
        out.append(f'<#{name}> a rr:TriplesMap ;\n'
                   f'  rr:logicalTable [ rr:sqlQuery """{sqlq}\n  """ ] ;\n'
                   f'  rr:subjectMap [ rr:template "{BASE}/{seg}/id/{tmpl}" ] ;\n'
                   f'  rr:predicateObjectMap [ rr:predicate aw:{prop} ;\n'
                   f'      rr:objectMap [ rr:column "v" ; rr:datatype {dtype} ] ] .\n')
        n_maps += 1
        n_dp += 1
    out.append(REPORTS_TO.replace("BASE", BASE))
    n_maps += 1
    n_op += 1

    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(out))

    print(f"[OK] {OUT}")
    print(f"     {n_maps} TriplesMaps, {n_dp} Datatype-, {n_op} ObjectProperty-Maps")
    cur.close()
    conn.close()


if __name__ == "__main__":
    main()
