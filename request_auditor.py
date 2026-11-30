"""RequestAuditor: published law-enforcement request records, audited.

One job: take the request tables a company publishes about the
law-enforcement requests it receives (requests received, accounts
specified, and how many requests ended in disclosure, by period,
category, and jurisdiction), import them without altering them, and
compute the arithmetic anyone should be able to check: totals,
disclosure rates, accounts per request, and divergence flags against
stated thresholds.

The import format is the column shape of Microsoft's published Law
Enforcement Requests Report tables, because that report is the record
this module was built to audit. The importer is a reader, not a
scraper: the published tables are downloaded as data files and
imported, per this build's import-first precedent (Census.import_csv).
Standard library only: csv and json, no third-party packages.

Every figure this module reports is computed from the imported records
and carries the records' source label. The module flags arithmetic
divergence. It does not characterize any company's or agency's conduct,
and it draws no conclusion the arithmetic does not state.

Malformed input fails loudly: a row whose counts are not integers, a
negative count, or a missing required column raises ValueError naming
the row, and nothing from that file is imported. A tally computed over
silently repaired data would not be an audit.
"""

import csv
import datetime
import json
import os

REQUIRED_COLUMNS = ["period", "category", "jurisdiction",
                    "requests_received", "accounts_specified",
                    "content_disclosed", "noncontent_disclosed",
                    "no_data_found", "rejected"]
COUNT_COLUMNS = REQUIRED_COLUMNS[3:]

# Stated thresholds. Every flag names the constant it was raised
# against, and the constant's value is printed next to the flag.
DISCLOSURE_RATE_OUTLIER_FACTOR = 1.5
ACCOUNTS_PER_REQUEST_OUTLIER_FACTOR = 1.5
MIN_REQUESTS_FOR_RATE_FLAG = 10
REQUESTS_PERIOD_CHANGE_PCT = 50.0

SAMPLE_LABEL = ("SAMPLE EXTRACT of the published report format: "
                "labeled sample figures for demonstration, not the "
                "published dataset")


def _now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def _parse_count(raw, row_no, column):
    """Parse one count cell. Accepts '245' and '245.0' (the published
    exports carry float-shaped integers); anything else is malformed."""
    text = (raw or "").strip().replace(",", "")
    if not text:
        raise ValueError("row %d: empty value in column %s"
                         % (row_no, column))
    try:
        value = int(text)
    except ValueError:
        try:
            as_float = float(text)
        except ValueError:
            raise ValueError("row %d: value %r in column %s is not a "
                             "number" % (row_no, raw, column))
        if as_float != int(as_float):
            raise ValueError("row %d: value %r in column %s is not a "
                             "whole count" % (row_no, raw, column))
        value = int(as_float)
    if value < 0:
        raise ValueError("row %d: negative count %d in column %s"
                         % (row_no, value, column))
    return value


class RequestAuditor:
    def __init__(self, records_path, log_path=None):
        self.path = records_path
        self.log_path = log_path or os.path.join(
            os.path.dirname(os.path.abspath(records_path)),
            "request_audit_log.json")
        self.records = []
        self.meta = {}
        self._load()

    # -- persistence ---------------------------------------------------
    def _load(self):
        if os.path.exists(self.path):
            with open(self.path) as f:
                doc = json.load(f)
            self.records = doc.get("records", [])
            self.meta = doc.get("meta", {})

    def _save(self):
        os.makedirs(os.path.dirname(os.path.abspath(self.path)),
                    exist_ok=True)
        with open(self.path, "w") as f:
            json.dump({"records": self.records, "meta": self.meta,
                       "exported_at": _now()}, f, indent=2)

    # -- import ----------------------------------------------------------
    def import_csv(self, csv_path, source_label=None):
        """Import one published-format CSV. All rows are validated
        before any record is stored: a malformed file imports nothing.

        Columns: period, category, jurisdiction, requests_received,
        accounts_specified, content_disclosed, noncontent_disclosed,
        no_data_found, rejected. Extra columns (the published exports
        carry percentage columns alongside the counts) are ignored.
        A jurisdiction row labeled TOTAL is stored as a published
        total and excluded from computed tallies, so it cannot double
        count the jurisdictions it sums.
        """
        label = source_label or (
            "published law-enforcement request report table, imported "
            "from %s on %s" % (os.path.basename(csv_path),
                               datetime.date.today().isoformat()))
        parsed = []
        with open(csv_path, newline="") as f:
            reader = csv.DictReader(f)
            missing = [c for c in REQUIRED_COLUMNS
                       if c not in (reader.fieldnames or [])]
            if missing:
                raise ValueError("missing required columns: %s"
                                 % ", ".join(missing))
            for row_no, row in enumerate(reader, start=2):
                period = (row.get("period") or "").strip()
                category = (row.get("category") or "").strip()
                jurisdiction = (row.get("jurisdiction") or "").strip()
                if not period or not category or not jurisdiction:
                    raise ValueError(
                        "row %d: period, category, and jurisdiction "
                        "must all be present" % row_no)
                record = {"period": period, "category": category,
                          "jurisdiction": jurisdiction}
                for col in COUNT_COLUMNS:
                    record[col] = _parse_count(row.get(col), row_no, col)
                record["disclosed"] = (record["content_disclosed"]
                                       + record["noncontent_disclosed"])
                record["is_published_total"] = (
                    jurisdiction.upper() == "TOTAL")
                record["source"] = label
                record["imported_at"] = _now()
                parsed.append(record)
        self.records.extend(parsed)
        self.meta["source_label"] = label
        self.meta["updated_at"] = _now()
        self._save()
        return len(parsed)

    # -- tallies and rates ----------------------------------------------
    def _counted(self):
        return [r for r in self.records if not r["is_published_total"]]

    def summary(self):
        """Totals per period, computed from the imported records."""
        by_period = {}
        for r in self._counted():
            p = by_period.setdefault(r["period"], {
                "requests_received": 0, "accounts_specified": 0,
                "disclosed": 0, "content_disclosed": 0,
                "noncontent_disclosed": 0, "no_data_found": 0,
                "rejected": 0, "records": 0})
            for col in COUNT_COLUMNS:
                p[col] += r[col]
            p["disclosed"] += r["disclosed"]
            p["records"] += 1
        for p in by_period.values():
            p["disclosure_rate"] = (p["disclosed"] / p["requests_received"]
                                    if p["requests_received"] else None)
        return {"by_period": by_period,
                "record_count": len(self._counted()),
                "published_total_rows": len(self.records)
                - len(self._counted()),
                "source": self.meta.get("source_label", "no imports yet")}

    def rates(self):
        """Per period, category, and jurisdiction: requests, accounts,
        accounts per request, disclosures, and the disclosure rate."""
        out = []
        for r in sorted(self._counted(),
                        key=lambda r: (r["period"], r["category"],
                                       r["jurisdiction"])):
            out.append({
                "period": r["period"], "category": r["category"],
                "jurisdiction": r["jurisdiction"],
                "requests_received": r["requests_received"],
                "accounts_specified": r["accounts_specified"],
                "accounts_per_request": (
                    r["accounts_specified"] / r["requests_received"]
                    if r["requests_received"] else None),
                "disclosed": r["disclosed"],
                "disclosure_rate": (
                    r["disclosed"] / r["requests_received"]
                    if r["requests_received"] else None),
                "source": r["source"]})
        return out

    # -- divergence flags --------------------------------------------------
    def flags(self):
        """Divergence flags against the stated module thresholds.

        Three checks, all arithmetic on the imported records:
        - a jurisdiction's disclosure rate above the rate for its
          period and category as a whole, by DISCLOSURE_RATE_OUTLIER_FACTOR;
        - a jurisdiction's accounts per request above the period and
          category figure, by ACCOUNTS_PER_REQUEST_OUTLIER_FACTOR;
        - a period-over-period change in a jurisdiction's requests
          larger than REQUESTS_PERIOD_CHANGE_PCT percent.
        Rate checks require at least MIN_REQUESTS_FOR_RATE_FLAG
        requests, so small counts cannot raise them.
        """
        flags = []
        counted = self._counted()
        groups = {}
        for r in counted:
            groups.setdefault((r["period"], r["category"]), []).append(r)
        for (period, category), rows in sorted(groups.items()):
            total_req = sum(r["requests_received"] for r in rows)
            if not total_req:
                continue
            overall_rate = (sum(r["disclosed"] for r in rows) / total_req)
            overall_apr = (sum(r["accounts_specified"] for r in rows)
                           / total_req)
            for r in rows:
                if r["requests_received"] < MIN_REQUESTS_FOR_RATE_FLAG:
                    continue
                rate = r["disclosed"] / r["requests_received"]
                if overall_rate > 0 and rate > (
                        overall_rate * DISCLOSURE_RATE_OUTLIER_FACTOR):
                    flags.append({
                        "kind": "disclosure_rate_outlier",
                        "period": period, "category": category,
                        "jurisdiction": r["jurisdiction"],
                        "value": round(rate, 4),
                        "comparison_value": round(overall_rate, 4),
                        "threshold": DISCLOSURE_RATE_OUTLIER_FACTOR,
                        "threshold_name":
                            "DISCLOSURE_RATE_OUTLIER_FACTOR",
                        "detail": ("disclosure rate %.1f%% vs %.1f%% for "
                                   "%s %s as a whole (factor %s, minimum "
                                   "%d requests)"
                                   % (rate * 100, overall_rate * 100,
                                      period, category,
                                      DISCLOSURE_RATE_OUTLIER_FACTOR,
                                      MIN_REQUESTS_FOR_RATE_FLAG)),
                        "source": r["source"]})
                apr = r["accounts_specified"] / r["requests_received"]
                if overall_apr > 0 and apr > (
                        overall_apr
                        * ACCOUNTS_PER_REQUEST_OUTLIER_FACTOR):
                    flags.append({
                        "kind": "accounts_per_request_outlier",
                        "period": period, "category": category,
                        "jurisdiction": r["jurisdiction"],
                        "value": round(apr, 4),
                        "comparison_value": round(overall_apr, 4),
                        "threshold":
                            ACCOUNTS_PER_REQUEST_OUTLIER_FACTOR,
                        "threshold_name":
                            "ACCOUNTS_PER_REQUEST_OUTLIER_FACTOR",
                        "detail": ("accounts per request %.2f vs %.2f for "
                                   "%s %s as a whole (factor %s, minimum "
                                   "%d requests)"
                                   % (apr, overall_apr, period, category,
                                      ACCOUNTS_PER_REQUEST_OUTLIER_FACTOR,
                                      MIN_REQUESTS_FOR_RATE_FLAG)),
                        "source": r["source"]})
        by_series = {}
        for r in counted:
            by_series.setdefault((r["category"], r["jurisdiction"]),
                                 {})[r["period"]] = r["requests_received"]
        for (category, jurisdiction), periods in sorted(by_series.items()):
            ordered = sorted(periods)
            for prev, cur in zip(ordered, ordered[1:]):
                before, after = periods[prev], periods[cur]
                if not before:
                    continue
                change = (after - before) / before * 100.0
                if abs(change) >= REQUESTS_PERIOD_CHANGE_PCT:
                    flags.append({
                        "kind": "requests_period_change",
                        "period": cur, "category": category,
                        "jurisdiction": jurisdiction,
                        "value": round(change, 1),
                        "comparison_value": before,
                        "threshold": REQUESTS_PERIOD_CHANGE_PCT,
                        "threshold_name": "REQUESTS_PERIOD_CHANGE_PCT",
                        "detail": ("requests changed %+.1f%% period over "
                                   "period: %d in %s to %d in %s "
                                   "(threshold %s%%)"
                                   % (change, before, prev, after, cur,
                                      REQUESTS_PERIOD_CHANGE_PCT)),
                        "source": self.meta.get("source_label", "")})
        return flags

    # -- audit record -------------------------------------------------------
    def audit(self):
        """Run the flag checks and append a dated summary record of
        the run to the audit log. Returns the flags raised."""
        raised = self.flags()
        log = []
        if os.path.exists(self.log_path):
            with open(self.log_path) as f:
                log = json.load(f)
        log.append({
            "run_at": _now(),
            "dataset": self.meta.get("source_label", "no imports yet"),
            "record_count": len(self._counted()),
            "flags_raised": len(raised),
            "flag_kinds": sorted({f["kind"] for f in raised}),
            "thresholds": {
                "DISCLOSURE_RATE_OUTLIER_FACTOR":
                    DISCLOSURE_RATE_OUTLIER_FACTOR,
                "ACCOUNTS_PER_REQUEST_OUTLIER_FACTOR":
                    ACCOUNTS_PER_REQUEST_OUTLIER_FACTOR,
                "MIN_REQUESTS_FOR_RATE_FLAG": MIN_REQUESTS_FOR_RATE_FLAG,
                "REQUESTS_PERIOD_CHANGE_PCT": REQUESTS_PERIOD_CHANGE_PCT,
            }})
        os.makedirs(os.path.dirname(os.path.abspath(self.log_path)),
                    exist_ok=True)
        with open(self.log_path, "w") as f:
            json.dump(log, f, indent=2)
        return raised

    def clear(self):
        self.records = []
        self.meta = {}
        self._save()
