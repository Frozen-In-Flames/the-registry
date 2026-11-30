$ python3 registry_cli.py patent record --title "Phase-cycle water valve" --inventor "A. Maker" --description "..."
recorded INV-000001 at 2026-10-15T19:57:18.491185+00:00
hash 778b20a62a45eed4...
$ python3 registry_cli.py patent audit
VALID: 1 records, chain valid through INV-000001
$ python3 registry_cli.py census seed --households 200 && python3 registry_cli.py census headcount
seeded 200 synthetic demo households (labeled)
persons: 596 | households: 200
source: SYNTHETIC DEMO DATA: generated locally for demonstration, not real people
$ python3 registry_cli.py disclose register --ticker MSFT --name "Microsoft Corp" && python3 registry_cli.py disclose pull --ticker MSFT
registered MSFT (Microsoft Corp) cik=unresolved
provenance: live
MSFT Microsoft Corp | source: SEC EDGAR companyfacts (data.sec.gov) | pulled: 2026-10-15T19:57:22.874381+00:00
  Assets                                        $758,376,000,000 (period 2026-06-30)
  Revenues                                      $16,039,000,000 (period 2010-06-30)
  RevenueFromContractWithCustomerExcludingAssessedTax $331,839,000,000 (period 2026-06-30)
  NetIncomeLoss                                 $133,749,000,000 (period 2026-06-30)
  Liabilities                                   $315,989,000,000 (period 2026-06-30)
  StockholdersEquity                            $442,387,000,000 (period 2026-06-30)
  CashAndCashEquivalentsAtCarryingValue         $20,935,000,000 (period 2026-06-30)
  LongTermDebt                                  $40,294,000,000 (period 2026-06-30)

## RequestAuditor (v0.2.0)

Recorded run against the bundled sample extract in
`data/samples/published_request_report_sample.csv`: the published
report's column format, with sample figures labeled as a sample, not
the published dataset. One divergence flag is raised, on the sample's
planted outlier.

```
$ python3 registry_cli.py requests import --csv data/samples/published_request_report_sample.csv --source "SAMPLE EXTRACT of the published report format: labeled sample figures for demonstration, not the published dataset"
imported 20 records from data/samples/published_request_report_sample.csv
source: SAMPLE EXTRACT of the published report format: labeled sample figures for demonstration, not the published dataset
$ python3 registry_cli.py requests summary
2024-H2: 9898 requests | 19589 accounts | 3058 disclosed | disclosure rate 30.9%
2025-H1: 10785 requests | 21352 accounts | 4235 disclosed | disclosure rate 39.3%
records: 16 counted, 4 published-total rows excluded
source: SAMPLE EXTRACT of the published report format: labeled sample figures for demonstration, not the published dataset
$ python3 registry_cli.py requests rates
2024-H2 Civil      Australia          22 requests |     26 accounts |  1.18 per request |      1 disclosed | rate 4.5%
2024-H2 Civil      Brazil             36 requests |     54 accounts |  1.50 per request |      2 disclosed | rate 5.6%
2024-H2 Civil      Germany           110 requests |    121 accounts |  1.10 per request |      6 disclosed | rate 5.5%
2024-H2 Civil      United States     280 requests |    308 accounts |  1.10 per request |     14 disclosed | rate 5.0%
2024-H2 Criminal   Australia         750 requests |   1500 accounts |  2.00 per request |    225 disclosed | rate 30.0%
2024-H2 Criminal   Brazil           1800 requests |   3780 accounts |  2.10 per request |    630 disclosed | rate 35.0%
2024-H2 Criminal   Germany           1400 requests |   2800 accounts |  2.00 per request |    420 disclosed | rate 30.0%
2024-H2 Criminal   United States     5500 requests |  11000 accounts |  2.00 per request |   1760 disclosed | rate 32.0%
2025-H1 Civil      Australia          25 requests |     30 accounts |  1.20 per request |      1 disclosed | rate 4.0%
2025-H1 Civil      Brazil             40 requests |     60 accounts |  1.50 per request |      3 disclosed | rate 7.5%
2025-H1 Civil      Germany           120 requests |    132 accounts |  1.10 per request |      6 disclosed | rate 5.0%
2025-H1 Civil      United States     300 requests |    330 accounts |  1.10 per request |     15 disclosed | rate 5.0%
2025-H1 Criminal   Australia         800 requests |   1600 accounts |  2.00 per request |    240 disclosed | rate 30.0%
2025-H1 Criminal   Brazil           2000 requests |   4200 accounts |  2.10 per request |   1600 disclosed | rate 80.0%
2025-H1 Criminal   Germany          1500 requests |   3000 accounts |  2.00 per request |    450 disclosed | rate 30.0%
2025-H1 Criminal   United States     6000 requests |  12000 accounts |  2.00 per request |   1920 disclosed | rate 32.0%
source: SAMPLE EXTRACT of the published report format: labeled sample figures for demonstration, not the published dataset
$ python3 registry_cli.py requests flags
FLAG disclosure_rate_outlier | 2025-H1 Criminal Brazil
  disclosure rate 80.0% vs 40.9% for 2025-H1 Criminal as a whole (factor 1.5, minimum 10 requests)
  threshold: DISCLOSURE_RATE_OUTLIER_FACTOR = 1.5 | source: SAMPLE EXTRACT of the published report format: labeled sample figures for demonstration, not the published dataset
audit run recorded in data/request_audit_log.json
```
