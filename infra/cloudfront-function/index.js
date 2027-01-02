// The one CloudFront Function (doc 15 §4.3, §7.1; doc 20 D5): runs on viewer
// request on every behaviour. Runtime cloudfront-js-2.0, under 10 KB.
//
// Terraform fills in the three values below with templatefile()
// (infra/modules/cloudfront_function). Keep JavaScript template literals and
// percent-brace sequences out of this file: templatefile would read them.

// CloudFront lower-cases header names in event.request.headers.
var ORIGIN_HEADER_NAME = ${origin_header_name};
var ORIGIN_HEADER_VALUE = ${origin_header_value};

// The compat route table from infra/cloudfront-function/publish_keys.json
// (A14). The first matching route wins.
var ROUTES = ${routes};

var RETIRED_BODY = JSON.stringify({
  detail:
    "This API route has been retired. Democracy Sausage's data is published at " +
    "https://democracysausage.org/data/elections.json. Questions: help@democracysausage.org",
});

// Round 58: the retired third-party query reads get 410 Gone. search/ is still
// served: its own behaviour sends it to Django (infra/modules/static_site).
var RETIRED = [
  "/api/0.1/polling_places/nearby/",
  "/api/0.1/polling_places/lookup/",
  "/api/0.1/polling_places/stall_lookup/",
];

var SEARCH = "/api/0.1/polling_places/search/";

// A request for a file: the path ends in an extension such as ".js" or ".pdf".
// Everything else is a page. The extension must start with a letter, as map URLs
// (/federal_election_2025/m/-33.86,151.21,z12.5) carry dots too.
var FILE = /\.[a-z][a-z0-9]*$/i;

var NUMERIC = /^\d+$/;

/**
 * Turn a compat request into its published key, using the route table.
 *
 * Returns the new URI ("/api/0.1/map/12.json"), null when no route matches,
 * or false when a route matches but its election id isn't numeric, so the
 * request goes to S3 unchanged and gets a 404. A query route whose parameter
 * is missing doesn't match, so the next route can (map_image/ without
 * election_id is the current map image). Other parameters are ignored.
 */
function compatUri(uri, querystring) {
  for (var i = 0; i < ROUTES.length; i++) {
    var route = ROUTES[i];
    var id = null;

    if (route.path.indexOf("{election_id}") !== -1) {
      var parts = route.path.split("{election_id}");
      if (
        uri.length <= parts[0].length + parts[1].length ||
        uri.indexOf(parts[0]) !== 0 ||
        uri.slice(-parts[1].length) !== parts[1]
      ) {
        continue;
      }
      id = uri.slice(parts[0].length, uri.length - parts[1].length);
    } else if (uri !== route.path) {
      continue;
    } else if (route.query) {
      var param = querystring[route.query];
      if (!param) {
        continue;
      }
      id = param.value;
    }

    if (id === null) {
      return "/" + route.key;
    }
    if (!NUMERIC.test(id)) {
      return false;
    }
    // The old API read "012" as election 12; the keys have no leading zeros.
    return "/" + route.key.replace("{election_id}", id.replace(/^0+(?=\d)/, ""));
  }
  return null;
}

function handler(event) {
  var request = event.request;
  var uri = request.uri;

  // 1. Only Cloudflare knows the secret header (round 146).
  var header = request.headers[ORIGIN_HEADER_NAME];
  if (!header || header.value !== ORIGIN_HEADER_VALUE) {
    return { statusCode: 403, statusDescription: "Forbidden" };
  }

  // 2. The /api/0.1 compatibility copies (doc 15 §4.3).
  if (uri.indexOf("/api/") === 0) {
    var rewritten = compatUri(uri, request.querystring);
    if (rewritten) {
      request.uri = rewritten;
      request.querystring = {};
      return request;
    }

    // 3. Old write URLs aren't matched (round 149): a GET falls through to a
    // 404. Writes never get here: the behaviours allow only GET and HEAD, so
    // CloudFront answers POST, PATCH and the rest with its own 403.
    if (RETIRED.indexOf(uri) !== -1) {
      return {
        statusCode: 410,
        statusDescription: "Gone",
        headers: { "content-type": { value: "application/json" } },
        body: { encoding: "text", data: RETIRED_BODY },
      };
    }

    // search/ goes back through Cloudflare to reach Django, and Cloudflare
    // refuses (error 1000) an X-Forwarded-For over 100 characters. CloudFront
    // always forwards that header, so start it afresh.
    if (uri === SEARCH) {
      delete request.headers["x-forwarded-for"];
    }
    return request;
  }

  // 4. Published data goes straight through.
  if (uri.indexOf("/data/") === 0) {
    return request;
  }

  // 5. Files go to S3 unchanged; a missing one is a 404 and CloudFront serves
  // 404.html.
  if (FILE.test(uri)) {
    return request;
  }

  // 6. Everything else is a page. The app shows its own "not found" for an
  // address it doesn't know.
  request.uri = "/index.html";
  return request;
}
