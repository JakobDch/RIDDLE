# -*- coding: utf-8 -*-
"""Prepare the AdventureWorks CSVs for Postgres \\copy.

Replaces the `update_csvs.rb` step of the lorint/AdventureWorks-for-Postgres
port (no Ruby needed). Reads the official Microsoft zip and writes plain
tab-separated files next to a patched install.sql.

Run:  python prepare_csvs.py <path-to-AdventureWorks-oltp-install-script.zip> <outdir>

Properties of the release files that this script handles:

1. 14 of the 69 CSVs use the SQL Server bcp format ('+|' field separator, '&|'
   record terminator); the other 55 are plain tab/newline and are copied as is.
2. XML columns contain raw newlines and literal tabs, so records are split on
   '+|'/'&|' first and whitespace inside each field is neutralised afterwards.
3. install.sql uses `CSV` mode, where '"' quotes; the XML columns are full of
   quotes (xmlns="..."), so QUOTE is set to a byte that never occurs.
4. Document.csv embeds NUL bytes in its binary `Document` column, which text
   COPY rejects, and needs an explicit column list because `DocumentNode` is
   added to the table before the copy runs.
5. ProductReview.csv has raw newlines inside the review texts. The port
   hard-codes the 4 reviews with 2013 dates (the release has 2024 dates); this
   script parses the 8 fields per record, writes quoted CSV and replaces the
   port's INSERT by a `\\copy`.
"""
import csv
import io
import os
import re
import sys
import zipfile

CUSTOM_FIELD_SEP = "+|"
CUSTOM_RECORD_SEP = "&|"


def convert(txt):
    """bcp-format text -> one physical tab-separated line per record."""
    out = []
    for rec in txt.split(CUSTOM_RECORD_SEP):
        rec = rec.lstrip("\n")
        if not rec.strip():
            continue
        fields = [
            f.replace("\x00", "").replace("\t", " ").replace("\n", " ")
            for f in rec.split(CUSTOM_FIELD_SEP)
        ]
        out.append("\t".join(fields))
    return "\n".join(out) + "\n"


# id, productid, reviewer, reviewdate, email, rating, comments (multi-line),
# modifieddate -- the trailing timestamp anchors the end of each record.
REVIEW_RE = re.compile(
    r"(\d+)\t(\d+)\t([^\t\n]*)\t([^\t\n]*)\t([^\t\n]*)\t(\d)\t(.*?)\t"
    r"(\d{4}-\d\d-\d\d [\d:.]+)(?:\n|$)", re.S)


def convert_reviews(txt):
    """ProductReview.csv -> quoted CSV that keeps the newlines in comments."""
    recs = REVIEW_RE.findall(txt)
    if sum(len(m.group(0)) for m in REVIEW_RE.finditer(txt)) != len(txt):
        raise SystemExit("ProductReview.csv: unparsed text left — format changed?")
    buf = io.StringIO()
    w = csv.writer(buf, delimiter="\t", quotechar='"', lineterminator="\n",
                   quoting=csv.QUOTE_MINIMAL)
    w.writerows(recs)
    return buf.getvalue()


def main(zip_path, outdir):
    os.makedirs(outdir, exist_ok=True)
    z = zipfile.ZipFile(zip_path)
    converted = plain = 0

    for name in z.namelist():
        if not name.lower().endswith(".csv"):
            continue
        raw = z.read(name)
        txt = (raw.decode("utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff")
               else raw.decode("utf-8"))
        txt = txt.replace("\r\n", "\n")
        base = os.path.basename(name)

        if base == "ProductReview.csv":
            data = convert_reviews(txt)
            converted += 1
        elif CUSTOM_RECORD_SEP in txt:
            data = convert(txt)
            converted += 1
        else:
            data = txt
            plain += 1

        with open(os.path.join(outdir, base), "w",
                  encoding="utf-8", newline="\n") as f:
            f.write(data)

    print(f"[OK] {converted} CSVs converted, {plain} already plain")
    return converted + plain


def patch_install_sql(src, dst):
    """Disable CSV quote handling and fix the Document copy."""
    s = open(src, encoding="utf-8", newline="").read()

    s = s.replace(r"DELIMITER E'\t' CSV", r"DELIMITER E'\t' CSV QUOTE E'\b'")
    # One statement already carried its own QUOTE clause -> would now be double.
    s = s.replace(r"CSV QUOTE E'\b' QUOTE E'\001'", r"CSV QUOTE E'\b'")

    old_doc = (r"\copy Production.Document FROM 'Document.csv' "
               r"DELIMITER E'\t' CSV QUOTE E'\b';")
    new_doc = (r"\copy Production.Document (Doc,DocumentLevel,Title,Owner,"
               r"FolderFlag,FileName,FileExtension,Revision,ChangeNumber,Status,"
               r"DocumentSummary,Document,rowguid,ModifiedDate) "
               r"FROM 'Document.csv' DELIMITER E'\t' CSV QUOTE E'\b';")
    if old_doc not in s:
        raise SystemExit("Document copy statement not found — install.sql changed?")
    s = s.replace(old_doc, new_doc)

    # Hard-coded 2013 reviews -> load the release file (see convert_reviews).
    i = s.find("-- This doesn't work:\n-- SELECT 'Copying data into Production.ProductReview';")
    j = s.find("SELECT 'Copying data into Production.ScrapReason';")
    if i < 0 or j < i:
        raise SystemExit("ProductReview block not found — install.sql changed?")
    s = (s[:i]
         + "SELECT 'Copying data into Production.ProductReview';\n"
         + r"""\copy Production.ProductReview FROM 'ProductReview.csv' DELIMITER E'\t' CSV QUOTE '"';"""
         + "\n\n" + s[j:])

    open(dst, "w", encoding="utf-8", newline="").write(s)
    print(f"[OK] install.sql patched -> {dst}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    zip_path, outdir = sys.argv[1], sys.argv[2]
    main(zip_path, outdir)

    here = os.path.dirname(os.path.abspath(__file__))
    src = os.path.join(here, "..", "data", "adventureworks_install.sql")
    if os.path.exists(src):
        patch_install_sql(src, os.path.join(outdir, "install.sql"))
    print("\nNow run:\n"
          f"  psql -d adventureworks -f {os.path.join(outdir, 'install.sql')}\n"
          "  (from inside the outdir, so the relative CSV paths resolve)")
