// Unit tests for the CloudFront Function (doc 20 D5). Run with:
//   node --test infra/cloudfront-function/
// The function is rendered the way Terraform's templatefile() renders it
// (infra/modules/cloudfront_function/main.tf), from the same publish_keys.json.

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const HEADER = "x-origin-verify";
const SECRET = "a".repeat(48); // D6's random_password: 48 characters, no specials.

const routes = JSON.parse(fs.readFileSync(path.join(__dirname, "publish_keys.json"), "utf8")).routes;
const source = fs
  .readFileSync(path.join(__dirname, "index.js"), "utf8")
  .replace("${origin_header_name}", JSON.stringify(HEADER))
  .replace("${origin_header_value}", JSON.stringify(SECRET))
  .replace("${routes}", JSON.stringify(routes));

const context = {};
vm.runInNewContext(source, context);

/** Run the function on a request with the secret header and the given query. */
function run(uri, querystring = {}, headers = { [HEADER]: { value: SECRET } }) {
  return context.handler({ request: { method: "GET", uri, querystring, headers } });
}

function qs(params) {
  return Object.fromEntries(Object.entries(params).map(([k, v]) => [k, { value: v }]));
}

test("rendered function fits CloudFront's 10 KB limit", () => {
  assert.ok(Buffer.byteLength(source) < 10240, `${Buffer.byteLength(source)} bytes`);
});

test("403 without the secret header, or with the wrong one", () => {
  for (const headers of [{}, { [HEADER]: { value: "wrong" } }, { [HEADER]: { value: "" } }]) {
    for (const uri of ["/", "/data/elections.json", "/api/0.1/map/", "/assets/index.js"]) {
      assert.equal(run(uri, qs({ election_id: "12" }), headers).statusCode, 403, uri);
    }
  }
});

const rewrites = [
  ["/api/0.1/map/", { election_id: "12" }, "/api/0.1/map/12.json"],
  ["/api/0.1/map/", { election_id: "12", s: "1701234567" }, "/api/0.1/map/12.json"],
  ["/api/0.1/elections/public/", {}, "/api/0.1/elections/public.json"],
  ["/api/0.1/elections/upcoming/", { s: "x" }, "/api/0.1/elections/upcoming.json"],
  ["/api/0.1/elections/42/stats/", {}, "/api/0.1/elections/42/stats.json"],
  ["/api/0.1/map_image/42/", {}, "/api/0.1/map_image/42.png"],
  ["/api/0.1/map/", { election_id: "012" }, "/api/0.1/map/12.json"],
  ["/api/0.1/elections/042/stats/", {}, "/api/0.1/elections/42/stats.json"],
  ["/api/0.1/map_image/", { election_id: "0" }, "/api/0.1/map_image/0.png"],
  ["/api/0.1/map_image/", { election_id: "42" }, "/api/0.1/map_image/42.png"],
  ["/api/0.1/map_image/", {}, "/api/0.1/current_map_image.png"],
  ["/api/0.1/current_map_image/", {}, "/api/0.1/current_map_image.png"],
];

for (const [uri, params, expected] of rewrites) {
  test(`compat rewrite ${uri}?${new URLSearchParams(params)} -> ${expected}`, () => {
    const request = run(uri, qs(params));
    assert.equal(request.uri, expected);
    assert.equal(Object.keys(request.querystring).length, 0);
  });
}

const passThrough = [
  // A missing or non-numeric election id goes to S3 as it is, which 404s.
  ["/api/0.1/map/", {}],
  ["/api/0.1/map/", { election_id: "abc" }],
  ["/api/0.1/map/", { election_id: "" }],
  ["/api/0.1/map_image/", { election_id: "1;drop" }],
  ["/api/0.1/elections/abc/stats/", {}],
  ["/api/0.1/map_image/x/", {}],
  // Old write URLs aren't matched (round 149).
  ["/api/0.1/stalls/", {}],
  ["/api/0.1/stalls/12/update_and_resubmit/", {}],
  ["/api/0.1/mail/opt_out/", {}],
  // Published data.
  ["/data/elections.json", {}],
  ["/data/upcoming_elections.json", {}],
  ["/data/12/v3-20270328093000/points.json", {}],
  ["/data/12/v3-20270328093000/cards/ab12.json", {}],
  // Real assets.
  ["/assets/index-B2x9.js", {}],
  ["/assets/index-B2x9.css", {}],
  ["/favicon.ico", {}],
  ["/robots.txt", {}],
  ["/manifest.webmanifest", {}],
  ["/index.html", {}],
  ["/404.html", {}],
  ["/favicon.ico/", {}],
  // Scanner probes, which would otherwise pass for election names.
  ["/.env", {}],
  ["/.env.production", {}],
  ["/.git/", {}],
  ["/wp-login.php", {}],
  // Unknown paths.
  ["/no/such/page", {}],
  ["/federal_election_2025/unknown/", {}],
  ["/add-stall/nsw_election_2027/unknown/", {}],
  ["/edit-stall/nsw_election_2027/submitted/extra/", {}],
  ["/federal_election_2025/m/-33.86,151.21,z12.5/extra/", {}],
  ["/federal_election_2025/place/Sydney/", {}],
  ["/about/team", {}],
];

for (const [uri, params] of passThrough) {
  test(`passes through ${uri}?${new URLSearchParams(params)}`, () => {
    const request = run(uri, qs(params));
    assert.equal(request.uri, uri);
    assert.equal(request.statusCode, undefined);
  });
}

test("search/ goes on to Django with its query string untouched", () => {
  const params = qs({ polling_place_names: "Anstey,St Mary's Hall", election_id: "42" });
  const request = run("/api/0.1/polling_places/search/", params);
  assert.equal(request.statusCode, undefined);
  assert.equal(request.uri, "/api/0.1/polling_places/search/");
  assert.equal(request.querystring, params);
});

test("X-Forwarded-For is dropped for search/ only", () => {
  const headers = () => ({
    [HEADER]: { value: SECRET },
    "x-forwarded-for": { value: "2001:db8::1, 192.0.2.1" },
    accept: { value: "application/json" },
  });
  const search = run("/api/0.1/polling_places/search/", {}, headers());
  assert.deepEqual(Object.keys(search.headers), [HEADER, "accept"]);
  assert.ok(run("/data/elections.json", {}, headers()).headers["x-forwarded-for"]);
});

test("search/ still needs the secret header", () => {
  assert.equal(run("/api/0.1/polling_places/search/", {}, {}).statusCode, 403);
});

for (const uri of [
  "/api/0.1/polling_places/nearby/",
  "/api/0.1/polling_places/lookup/",
  "/api/0.1/polling_places/stall_lookup/",
]) {
  test(`410 for retired ${uri}`, () => {
    const response = run(uri, qs({ election_id: "42" }));
    assert.equal(response.statusCode, 410);
    assert.equal(response.headers["content-type"].value, "application/json");
    assert.match(JSON.parse(response.body.data).detail, /help@democracysausage\.org/);
  });
}

const appRoutes = [
  "/",
  "/elections",
  "/elections/",
  "/about",
  "/media",
  "/embed",
  "/debug",
  "/sausagelytics",
  "/sausagelytics/nsw_election_2027/",
  "/add-stall",
  "/add-stall/nsw_election_2027/search/gps/151.21,-33.86/",
  "/edit-stall/nsw_election_2027/submitted/",
  "/federal_election_2025",
  "/federal_election_2025/",
  // A map URL with dots.
  "/federal_election_2025/m/-33.86,151.21,z12.5/",
  "/federal_election_2025/place/Sydney/151.21,-33.86/m/-33.86,151.21,z12.5/",
  "/federal_election_2025/gps/151.21,-33.86/m/-33.86,151.21,z12.5/",
  "/federal_election_2025/by_ids/1,2,3/m/-33.86,151.21,z12.5/",
  "/federal_election_2025/search/place/Sydney/m/-33.86,151.21,z12.5/",
  "/federal_election_2025/polling_places/St_Mary's_Hall/St._Mary's/NSW/",
  "/federal_election_2025/stalls/123/",
  "/federal_election_2025/polling_places/Hall/NSW/m/-33.86,151.21,z12.5/",
  "/federal_election_2025/search/gps/m/-33.86,151.21,z12.5/",
  "/add-stall/nsw_election_2027/polling_places/Hall/Hall_Premises/NSW/submitter/owner/",
  "/add-stall/nsw_election_2027/location/Name/1_Main_St/NSW/151.21,-33.86/",
  // React Router matches case-blind.
  "/About",
  "/federal_election_2025/Search/M/-33.86,151.21,z12.5/",
  // Election names can contain dots.
  "/st._example_election_2027",
  "/st._example_election_2027/m/-33.86,151.21,z12.5/",
];

for (const uri of appRoutes) {
  test(`app route ${uri} -> /index.html`, () => {
    assert.equal(run(uri).uri, "/index.html");
  });
}
