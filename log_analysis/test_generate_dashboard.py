import csv
import gzip
import json
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

from log_analysis.generate_dashboard import (
    DATA_CACHE_NAME,
    DATA_MODEL_VERSION,
    EXPORT_NAME,
    MAX_GROUPS_PER_DIMENSION,
    UNPARSED_REQUEST_TARGET,
    client_network,
    collapse_domain,
    collapsed_referrer_domain,
    error_signature,
    generate_election_dashboard,
    has_embed_parameter,
    load_election_metadata,
    parse_access_line,
    parse_error_line,
    request_category,
    rerender_election_dashboard,
    safe_json,
    serialize_client_activity,
    serialize_dimension,
    spreadsheet_safe_value,
)


class LogParsingTests(unittest.TestCase):
    def test_parse_access_line_extracts_dashboard_dimensions(self):
        line = (
            '203.0.113.7 - - [01/Apr/2025:12:34:56 +1000] '
            '"GET /federal_election_2025?embed=1 HTTP/1.1" 200 123 '
            '"https://example.com/place" "ExampleBot/1.0" "-"'
        )

        parsed = parse_access_line(line)

        self.assertIsNotNone(parsed)
        self.assertEqual(parsed["date"], "2025-04-01")
        self.assertEqual(parsed["ip"], "203.0.113.7")
        self.assertEqual(parsed["status"], "200")
        self.assertEqual(parsed["target"], "/federal_election_2025?embed=1")
        self.assertTrue(has_embed_parameter(parsed["target"]))
        self.assertEqual(request_category(parsed["target"]), "Embedded requests")

    def test_parse_access_line_rejects_unexpected_format(self):
        self.assertIsNone(parse_access_line("not an nginx access line"))

    def test_election_map_paths_categorise_per_election(self):
        """Title an election-pages category from any election's map path.

        Returns:
            None.
        """
        self.assertEqual(
            request_category("/federal_election_2025/m/@-29.4,133.3,z4/"),
            "Federal Election 2025",
        )
        self.assertEqual(
            request_category("/victorian_election_2026"),
            "Victorian Election 2026",
        )
        self.assertEqual(
            request_category("/new_south_wales_election_2027/m/@-32.1,147.2,z6/"),
            "New South Wales Election 2027",
        )
        self.assertEqual(request_category("/election_guide"), "Other requests")

    def test_parse_access_line_preserves_records_with_unparsed_requests(self):
        """Retain request records when no method and target can be separated.

        Returns:
            None.
        """
        for request in ("", "single-token"):
            with self.subTest(request_is_empty=not request):
                line = (
                    "203.0.113.7 - - [01/Apr/2025:12:34:56 +1000] "
                    f'"{request}" 400 0 "-" "Probe/1.0" "-"'
                )

                parsed = parse_access_line(line)

                self.assertIsNotNone(parsed)
                self.assertEqual(parsed["target"], UNPARSED_REQUEST_TARGET)
                self.assertEqual(parsed["status"], "400")
                self.assertEqual(parsed["user_agent"], "Probe/1.0")
                self.assertEqual(
                    request_category(parsed["target"]),
                    "Unparsed requests",
                )

    def test_error_signature_removes_volatile_request_details(self):
        signature = error_signature(
            'upstream failed for "/private/place?id=12", client: 203.0.113.9'
        )

        self.assertNotIn("203.0.113.9", signature)
        self.assertNotIn("/private/place", signature)
        self.assertNotIn("id=12", signature)

    def test_parse_error_line_returns_date_severity_and_safe_signature(self):
        line = (
            '2025/04/01 12:34:56 [warn] 1#1: *12 upstream timed out, '
            'client: 203.0.113.9, request: "GET /private/place HTTP/1.1"'
        )

        parsed = parse_error_line(line)

        self.assertEqual(parsed[0], "2025-04-01")
        self.assertEqual(parsed[1], "warn")
        self.assertEqual(parsed[2], "upstream timed out")

    def test_timezone_parsers_keep_cached_days_separate(self):
        """Respect each timezone and source offset when reusing parsed dates.

        Returns:
            None.
        """
        error_line = "2025/04/01 16:30:00 [error] 1#1: upstream timed out"
        for zone, offset, expected in (
            ("Australia/Perth", "+0000", "2025-04-02"),
            ("UTC", "+0000", "2025-04-01"),
            ("Australia/Perth", "+1000", "2025-04-01"),
        ):
            with self.subTest(zone=zone, offset=offset):
                line = (
                    f"203.0.113.7 - - [01/Apr/2025:16:30:00 {offset}] "
                    '"GET / HTTP/1.1" 200 1 "-" "A/1.0" "-"'
                )
                parsed = parse_access_line(line, ZoneInfo(zone))
                self.assertIsNotNone(parsed)
                self.assertEqual(parsed["date"], expected)

                error = parse_error_line(error_line, ZoneInfo(zone))
                self.assertIsNotNone(error)
                self.assertEqual(
                    error[0],
                    "2025-04-02" if zone == "Australia/Perth" else "2025-04-01",
                )

    def test_safe_json_escapes_html_script_delimiters(self):
        serialized = safe_json({"value": "</script><img src=x>&"})

        self.assertNotIn("</script>", serialized)
        self.assertIn("\\u003c/script\\u003e", serialized)

    def test_dimension_serialization_caps_dashboard_groups_by_total(self):
        counts = Counter(
            {
                ("2025-04-01", f"value-{index:04d}"): 1
                for index in range(MAX_GROUPS_PER_DIMENSION + 2)
            }
        )
        counts[("2025-04-02", "value-1001")] += 1

        dimension = serialize_dimension(
            counts,
            {"2025-04-01": 0, "2025-04-02": 1},
        )

        self.assertEqual(dimension["total_groups"], 1002)
        self.assertEqual(dimension["included_groups"], 1000)
        self.assertEqual(dimension["rows"][0]["value"], "value-1001")
        self.assertEqual(dimension["rows"][0]["counts"], [[0, 1], [1, 1]])
        self.assertNotIn(
            "value-1000",
            {row["value"] for row in dimension["rows"]},
        )

    def test_client_activity_keeps_exact_days_for_filtered_unique_ip_count(self):
        counts = Counter(
            {
                ("2025-04-01", "203.0.113.7"): 1,
                ("2025-04-03", "203.0.113.7"): 2,
                ("2025-04-02", "203.0.113.8"): 1,
            }
        )

        activity = serialize_client_activity(
            counts,
            {"2025-04-01": 0, "2025-04-02": 1, "2025-04-03": 2},
        )

        self.assertEqual(
            activity,
            [
                ("203.0.113.7", [0, 2]),
                ("203.0.113.8", [1]),
            ],
        )

    def test_spreadsheet_export_values_cannot_start_formulas(self):
        self.assertEqual(spreadsheet_safe_value("=1+1"), "'=1+1")
        self.assertEqual(spreadsheet_safe_value("\t@SUM(A1:A2)"), "'\t@SUM(A1:A2)")
        self.assertEqual(spreadsheet_safe_value("/ordinary/path"), "/ordinary/path")

    def test_referrer_domains_collapse_to_one_row_per_site(self):
        """Group referrer subdomains while keeping exact-value cases intact.

        Returns:
            None.
        """
        # Subdomains collapse to the registrable domain, including two-part
        # public suffixes such as com.au.
        self.assertEqual(collapse_domain("m.facebook.com"), "facebook.com")
        self.assertEqual(collapse_domain("lm.facebook.com"), "facebook.com")
        self.assertEqual(collapse_domain("www.google.com.au"), "google.com.au")
        self.assertEqual(collapse_domain("vote.greens.org.au"), "greens.org.au")

        # Values that must stay exact: our own subdomains, IPs, reverse-DNS
        # app identifiers, short domains, and the sentinel labels.
        self.assertEqual(
            collapse_domain("admin.democracysausage.org"),
            "admin.democracysausage.org",
        )
        # ...except www, which is an alias for the bare site.
        self.assertEqual(
            collapse_domain("www.democracysausage.org"), "democracysausage.org"
        )
        self.assertEqual(collapse_domain("170.64.252.32"), "170.64.252.32")
        self.assertEqual(
            collapse_domain("com.reddit.frontpage"), "com.reddit.frontpage"
        )
        self.assertEqual(collapse_domain("t.co"), "t.co")
        self.assertEqual(collapse_domain("No referrer"), "No referrer")

        # End-to-end from a raw referrer URL.
        self.assertEqual(
            collapsed_referrer_domain("https://old.reddit.com/r/australia"),
            "reddit.com",
        )

    def test_client_ips_group_into_cidr_networks(self):
        """Map client IPs to /24 (IPv4) and /48 (IPv6) CIDR blocks.

        Returns:
            None.
        """
        self.assertEqual(client_network("203.0.113.57"), "203.0.113.0/24")
        self.assertEqual(client_network("203.0.113.212"), "203.0.113.0/24")
        self.assertEqual(
            client_network("2001:db8:abcd:12::7"), "2001:db8:abcd::/48"
        )
        self.assertEqual(client_network("not-an-ip"), "Invalid address")

    def test_generates_an_offline_dashboard_from_local_fixture_logs(self):
        """Generate local assets with navigable sections and expanded tables.

        Returns:
            None.
        """
        with tempfile.TemporaryDirectory() as temporary_directory:
            election_dir = Path(temporary_directory) / "sample-election-2025"
            nginx_dir = election_dir / "logs" / "nginx"
            nginx_dir.mkdir(parents=True)
            (nginx_dir / "access.log").write_text(
                '203.0.113.7 - - [01/Apr/2025:12:34:56 +1000] '
                '"GET /?embed=1 HTTP/1.1" 200 123 "-" '
                '"TestAgent/1.0 </script>" "-"\n'
                '203.0.113.9 - - [02/Apr/2025:12:34:56 +1000] '
                '"" 400 0 "-" "Probe/1.0" "-"\n'
                '203.0.113.8 - - [03/Apr/2025:12:34:56 +1000] '
                '"GET / HTTP/1.1" 404 99 "-" "=1+1" "-"\n',
                encoding="utf-8",
            )
            (nginx_dir / "error.log").write_text(
                "2025/04/01 12:35:00 [error] 1#1: upstream timed out, "
                'client: 203.0.113.7, request: "GET / HTTP/1.1"\n',
                encoding="utf-8",
            )
            template = (
                Path(__file__).parent / "dashboard_template.html"
            )

            output_path, export_path, data = generate_election_dashboard(
                election_dir, template
            )

            self.assertEqual(output_path, election_dir / "dashboard.html")
            self.assertEqual(export_path, election_dir / EXPORT_NAME)
            self.assertTrue(output_path.is_file())
            self.assertTrue(export_path.is_file())
            self.assertEqual(data["logs"]["access_parsed"], 3)
            self.assertEqual(data["logs"]["error_parsed"], 1)
            self.assertEqual(
                data["days"],
                ["2025-04-01", "2025-04-02", "2025-04-03"],
            )
            self.assertEqual(data["daily"]["requests"], [1, 1, 1])
            self.assertEqual(
                data["client_activity_days"],
                [
                    ("203.0.113.7", [0]),
                    ("203.0.113.8", [2]),
                    ("203.0.113.9", [1]),
                ],
            )
            document = output_path.read_text(encoding="utf-8")
            self.assertIn("Sample Election 2025 server logs", document)
            self.assertIn("Tabler v1.7.5", document)
            self.assertIn("Copyright (c) 2018-2026 The Tabler Authors", document)
            self.assertIn("Copyright (c) 2011-2026 The Bootstrap Authors", document)
            self.assertNotIn("{{TABLER_CSS}}", document)
            self.assertNotIn("{{TABLER_LICENSES}}", document)
            self.assertNotIn('<link rel="stylesheet"', document)
            self.assertNotIn('"TestAgent/1.0 </script>"', document)
            self.assertIn("\\u003c/script\\u003e", document)
            self.assertIn("HTTP 5xx responses", document)
            self.assertIn("full grouped-data CSV export", document)
            self.assertIn(
                '<nav class="navbar navbar-vertical dashboard-nav" aria-label="Dashboard sections">',
                document,
            )
            self.assertIn('href="#panel-request_urls"', document)
            self.assertIn(
                '<details id="daily-counts" class="daily-panel" open>',
                document,
            )
            self.assertIn("details.open = true;", document)

            with gzip.open(export_path, "rt", encoding="utf-8", newline="") as source:
                exported_rows = list(csv.DictReader(source))
            request_rows = [
                row for row in exported_rows if row["dimension"] == "request_urls"
            ]
            self.assertEqual(len(request_rows), 3)
            self.assertIn(
                {
                    "dimension": "request_urls",
                    "value": "/?embed=1",
                    "date": "2025-04-01",
                    "count": "1",
                },
                request_rows,
            )
            self.assertIn(
                {
                    "dimension": "request_urls",
                    "value": UNPARSED_REQUEST_TARGET,
                    "date": "2025-04-02",
                    "count": "1",
                },
                request_rows,
            )
            self.assertIn(
                {
                    "dimension": "request_categories",
                    "value": "Unparsed requests",
                    "date": "2025-04-02",
                    "count": "1",
                },
                exported_rows,
            )
            self.assertIn(
                {
                    "dimension": "user_agents",
                    "value": "'=1+1",
                    "date": "2025-04-03",
                    "count": "1",
                },
                exported_rows,
            )

    def test_render_only_rebuilds_dashboard_from_cache_without_logs(self):
        """Re-render from the cached data model after the raw logs are gone.

        A full generation writes `dashboard-data.json`; a later template-only
        re-render must rebuild `dashboard.html` from that cache alone, keep the
        original data timestamp, and fail with a clear message when no cache
        exists.

        Returns:
            None.
        """
        with tempfile.TemporaryDirectory() as temporary_directory:
            election_dir = Path(temporary_directory) / "sample-election-2025"
            nginx_dir = election_dir / "logs" / "nginx"
            nginx_dir.mkdir(parents=True)
            (nginx_dir / "access.log").write_text(
                '203.0.113.7 - - [01/Apr/2025:12:34:56 +1000] '
                '"GET / HTTP/1.1" 200 123 "-" "TestAgent/1.0" "-"\n',
                encoding="utf-8",
            )
            template = Path(__file__).parent / "dashboard_template.html"

            # No cache yet: re-rendering must point at the full run instead.
            with self.assertRaises(FileNotFoundError):
                rerender_election_dashboard(election_dir, template)

            output_path, _, data = generate_election_dashboard(
                election_dir, template
            )
            cache_path = election_dir / DATA_CACHE_NAME
            self.assertTrue(cache_path.is_file())

            # Deleting the logs proves the re-render never touches them.
            (nginx_dir / "access.log").unlink()
            output_path.unlink()

            rendered_path, cached_data = rerender_election_dashboard(
                election_dir, template
            )

            self.assertEqual(rendered_path, election_dir / "dashboard.html")
            self.assertTrue(rendered_path.is_file())
            self.assertEqual(cached_data["generated_at"], data["generated_at"])
            document = rendered_path.read_text(encoding="utf-8")
            self.assertIn("Sample Election 2025 server logs", document)
            self.assertNotIn("{{DASHBOARD_DATA}}", document)

            # A cache from an older data model must be refused, with the fix
            # (a full regeneration) named in the error.
            cache = json.loads(cache_path.read_text(encoding="utf-8"))
            cache["version"] = DATA_MODEL_VERSION - 1
            cache_path.write_text(json.dumps(cache), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "full generation"):
                rerender_election_dashboard(election_dir, template)

    def test_cloudflare_logs_count_each_visitor_request_once(self):
        """Read Logpush files, keeping only visitors to the public site.

        Returns:
            None.
        """
        request = {
            # 00:30 the next day in Perth.
            "EdgeStartTimestamp": "2027-03-26T16:30:00Z",
            "ClientIP": "203.0.113.7",
            "ClientRequestHost": "democracysausage.org",
            "ClientRequestMethod": "GET",
            "ClientRequestURI": "/new_south_wales_election_2027?embed=1",
            "ClientRequestReferer": "https://news.example.com/story",
            "ClientRequestUserAgent": "TestAgent/1.0",
            "ClientRequestSource": "eyeball",
            "EdgeResponseStatus": 200,
        }
        search = "/api/0.1/polling_places/search/?search_term=x"
        first_file = [
            request,
            {**request, "ClientRequestURI": search, "ClientRequestReferer": ""},
            # The same search on its way to Django, and other skipped traffic.
            {
                **request,
                "ClientRequestURI": search,
                "ClientRequestHost": "backend.democracysausage.org",
            },
            {**request, "ClientRequestHost": "admin.democracysausage.org"},
            {**request, "ClientRequestSource": "healthcheck"},
        ]
        second_file = [
            {
                **request,
                "ClientRequestURI": "/data/elections.json",
                "ClientRequestUserAgent": "",
                "EdgeResponseStatus": 304,
            },
            # Outside the log window.
            {**request, "EdgeStartTimestamp": "2027-03-20T00:00:00Z"},
        ]
        with tempfile.TemporaryDirectory() as temporary_directory:
            election_dir = Path(temporary_directory) / "nsw-election-2027"
            logs_dir = election_dir / "logs" / "cloudflare"
            for day, name, lines in (
                ("20270326", "a.log.gz", [json.dumps(r) for r in first_file]),
                (
                    "20270327",
                    "b.log.gz",
                    [json.dumps(r) for r in second_file] + ["not json"],
                ),
            ):
                (logs_dir / day).mkdir(parents=True)
                with gzip.open(logs_dir / day / name, "wt", encoding="utf-8") as log:
                    log.write("\n".join(lines) + "\n")
            (election_dir / "election.json").write_text(
                '{"timezone": "Australia/Perth",'
                ' "log_window": {"from": "2027-03-27", "to": "2027-03-28"}}',
                encoding="utf-8",
            )
            template = Path(__file__).parent / "dashboard_template.html"

            _, export_path, data = generate_election_dashboard(
                election_dir, template
            )
            with gzip.open(export_path, "rt", encoding="utf-8") as export:
                rows = list(csv.DictReader(export))

        self.assertEqual(data["days"], ["2027-03-27"])
        self.assertEqual(data["daily"]["requests"], [3])
        self.assertEqual(data["daily"]["embedded"], [1])
        self.assertEqual(data["logs"]["access_parsed"], 3)
        self.assertEqual(data["logs"]["access_malformed"], 1)
        self.assertEqual(data["logs"]["access_out_of_window"], 1)
        counts = {(row["dimension"], row["value"]): row["count"] for row in rows}
        self.assertEqual(counts["request_categories", "API requests"], "1")
        self.assertEqual(counts["request_categories", "Published data"], "1")
        self.assertEqual(counts["referrer_domains", "No referrer"], "1")
        self.assertEqual(counts["user_agents", "No user agent"], "1")
        self.assertEqual(counts["status_codes", "304"], "1")

    def test_empty_or_damaged_cloudflare_logs_are_reported(self):
        """Stop with a clear error rather than report partial totals.

        Returns:
            None.
        """
        template = Path(__file__).parent / "dashboard_template.html"
        with tempfile.TemporaryDirectory() as temporary_directory:
            election_dir = Path(temporary_directory) / "nsw-election-2027"
            logs_dir = election_dir / "logs" / "cloudflare"
            logs_dir.mkdir(parents=True)
            with self.assertRaisesRegex(FileNotFoundError, "No Cloudflare log files"):
                generate_election_dashboard(election_dir, template)

            cut_short = gzip.compress(b"{}\n" * 1000)[:-12]
            (logs_dir / "a.log.gz").write_bytes(cut_short)
            with self.assertRaisesRegex(ValueError, "a.log.gz"):
                generate_election_dashboard(election_dir, template)

    def test_election_window_excludes_out_of_range_lines(self):
        """Drop log lines outside election.json's window, inclusively.

        Returns:
            None.
        """
        with tempfile.TemporaryDirectory() as temporary_directory:
            election_dir = Path(temporary_directory) / "sample-election-2025"
            nginx_dir = election_dir / "logs" / "nginx"
            nginx_dir.mkdir(parents=True)
            (nginx_dir / "access.log").write_text(
                '203.0.113.7 - - [31/Mar/2025:23:59:59 +1000] '
                '"GET /early HTTP/1.1" 200 1 "-" "A/1.0" "-"\n'
                '203.0.113.7 - - [01/Apr/2025:00:00:01 +1000] '
                '"GET /start-boundary HTTP/1.1" 200 1 "-" "A/1.0" "-"\n'
                '203.0.113.8 - - [02/Apr/2025:12:00:00 +1000] '
                '"GET /inside HTTP/1.1" 200 1 "-" "A/1.0" "-"\n'
                '203.0.113.9 - - [03/Apr/2025:23:59:59 +1000] '
                '"GET /end-boundary HTTP/1.1" 200 1 "-" "A/1.0" "-"\n'
                '203.0.113.9 - - [04/Apr/2025:00:00:01 +1000] '
                '"GET /late HTTP/1.1" 200 1 "-" "A/1.0" "-"\n',
                encoding="utf-8",
            )
            (nginx_dir / "error.log").write_text(
                "2025/03/31 12:00:00 [error] 1#1: too early\n"
                "2025/04/02 12:00:00 [error] 1#1: in window\n",
                encoding="utf-8",
            )
            (election_dir / "election.json").write_text(
                '{"election_date": "2025-04-03",'
                ' "log_window": {"from": "2025-04-01", "to": "2025-04-03"}}',
                encoding="utf-8",
            )
            template = Path(__file__).parent / "dashboard_template.html"

            _, _, data = generate_election_dashboard(election_dir, template)

            # Boundary days are inclusive; one access line on each side and
            # one error line fall outside and are tallied, not counted.
            self.assertEqual(data["logs"]["access_parsed"], 3)
            self.assertEqual(data["logs"]["access_out_of_window"], 2)
            self.assertEqual(data["logs"]["error_parsed"], 1)
            self.assertEqual(data["logs"]["error_out_of_window"], 1)
            self.assertEqual(data["days"], ["2025-04-01", "2025-04-02", "2025-04-03"])
            self.assertEqual(data["election_date"], "2025-04-03")
            self.assertEqual(data["log_window"], ["2025-04-01", "2025-04-03"])

    def test_missing_election_metadata_changes_nothing(self):
        """Without election.json, every parsed line still counts.

        Returns:
            None.
        """
        with tempfile.TemporaryDirectory() as temporary_directory:
            election_dir = Path(temporary_directory) / "sample-election-2025"
            self.assertIsNone(load_election_metadata(election_dir))

            nginx_dir = election_dir / "logs" / "nginx"
            nginx_dir.mkdir(parents=True)
            (nginx_dir / "access.log").write_text(
                '203.0.113.7 - - [31/Dec/2022:23:59:59 +1000] '
                '"GET /old HTTP/1.1" 200 1 "-" "A/1.0" "-"\n'
                '203.0.113.7 - - [01/Apr/2025:00:00:01 +1000] '
                '"GET /new HTTP/1.1" 200 1 "-" "A/1.0" "-"\n',
                encoding="utf-8",
            )
            template = Path(__file__).parent / "dashboard_template.html"

            _, _, data = generate_election_dashboard(election_dir, template)

            self.assertEqual(data["logs"]["access_parsed"], 2)
            self.assertEqual(data["logs"]["access_out_of_window"], 0)
            self.assertIsNone(data["election_date"])
            self.assertIsNone(data["log_window"])

    def test_election_timezone_applies_before_window_filtering(self):
        """Use local midnight boundaries in serial and parallel report runs.

        Returns:
            None.
        """
        with tempfile.TemporaryDirectory() as temporary_directory:
            election_dir = Path(temporary_directory) / "sample-election-2025"
            nginx_dir = election_dir / "logs" / "nginx"
            nginx_dir.mkdir(parents=True)
            timestamps = (
                "31/Mar/2025:15:59:59",
                "31/Mar/2025:16:00:00",
                "01/Apr/2025:15:59:59",
                "01/Apr/2025:16:00:00",
            )
            (nginx_dir / "access.log").write_text(
                "".join(
                    f"203.0.113.7 - - [{timestamp} +0000] "
                    '"GET / HTTP/1.1" 200 1 "-" "A/1.0" "-"\n'
                    for timestamp in timestamps
                ),
                encoding="utf-8",
            )
            (nginx_dir / "error.log").write_text(
                "2025/03/31 15:59:59 [error] 1#1: before window\n"
                "2025/03/31 16:00:00 [error] 1#1: at start\n"
                "2025/04/01 15:59:59 [error] 1#1: at end\n"
                "2025/04/01 16:00:00 [error] 1#1: after window\n",
                encoding="utf-8",
            )
            (election_dir / "election.json").write_text(
                json.dumps(
                    {
                        "timezone": "Australia/Perth",
                        "log_window": {"from": "2025-04-01", "to": "2025-04-01"},
                    }
                ),
                encoding="utf-8",
            )
            template = Path(__file__).parent / "dashboard_template.html"

            for parallel in (False, True):
                with (
                    self.subTest(parallel=parallel),
                    patch(
                        "log_analysis.generate_dashboard.PARALLEL_PARSE_THRESHOLD",
                        0 if parallel else 8 * 1024 * 1024,
                    ),
                    patch(
                        "log_analysis.generate_dashboard.os.cpu_count", return_value=2
                    ),
                ):
                    _, export_path, data = generate_election_dashboard(
                        election_dir, template
                    )

                    self.assertEqual(data["days"], ["2025-04-01"])
                    self.assertEqual(data["daily"]["requests"], [2])
                    self.assertEqual(data["daily"]["error_events"], [2])
                    self.assertEqual(data["logs"]["access_out_of_window"], 2)
                    self.assertEqual(data["logs"]["error_out_of_window"], 2)
                    with gzip.open(export_path, "rt", encoding="utf-8") as export:
                        self.assertEqual(
                            {row["date"] for row in csv.DictReader(export)},
                            {"2025-04-01"},
                        )

                    _, cached = rerender_election_dashboard(election_dir, template)
                    self.assertEqual(cached["timezone"], "Australia/Perth")
                    self.assertEqual(cached["daily"], data["daily"])

    def test_invalid_election_timezone_is_reported(self):
        """Reject unknown or non-string timezones instead of using server dates.

        Returns:
            None.
        """
        with tempfile.TemporaryDirectory() as temporary_directory:
            election_dir = Path(temporary_directory)
            for timezone in ("Not/A_Timezone", "", 123):
                with self.subTest(timezone=timezone):
                    (election_dir / "election.json").write_text(
                        json.dumps({"timezone": timezone}),
                        encoding="utf-8",
                    )
                    with self.assertRaisesRegex(
                        ValueError, "Invalid election metadata"
                    ):
                        load_election_metadata(election_dir)


if __name__ == "__main__":
    unittest.main()
