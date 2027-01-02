// The one CloudFront Function (doc 15 §4.3, §7.1; doc 20 D5): runs on viewer
// request on every behaviour. Runtime cloudfront-js-2.0, under 10 KB.
//
// Terraform fills in the two values below with templatefile()
// (infra/modules/cloudfront_function). Keep JavaScript template literals and
// percent-brace sequences out of this file: templatefile would read them.

// CloudFront lower-cases header names in event.request.headers.
var ORIGIN_HEADER_NAME = ${origin_header_name};
var ORIGIN_HEADER_VALUE = ${origin_header_value};

var RETIRED_BODY = JSON.stringify({
  detail:
    "This API route has been retired. Democracy Sausage's data is published at " +
    "https://democracysausage.org/data/elections.json. Questions: help@democracysausage.org",
});

// Round 58: the retired third-party query reads get 410 Gone.
var RETIRED = [
  "/api/0.1/polling_places/nearby/",
  "/api/0.1/polling_places/lookup/",
  "/api/0.1/polling_places/stall_lookup/",
];

// Django still answers these: the search external API users call, and the opt-out
// links in emails. Their own behaviours send them there (infra/modules/static_site).
var DJANGO = ["/api/0.1/polling_places/search/", "/api/0.1/mail/opt_out/"];

// A request for a file: the path ends in an extension such as ".js" or ".pdf".
// Everything else is a page. The extension must start with a letter, as map URLs
// (/federal_election_2025/m/-33.86,151.21,z12.5) carry dots too.
var FILE = /\.[a-z][a-z0-9]*$/i;

/**
 * Return the map image an old API address is for, or null if it isn't one.
 *
 * map_image/12/ and map_image/?election_id=12 are election 12's image;
 * map_image/ and current_map_image/ are the current one. Link previews and the
 * site use these. Django writes the files (publish_keys.py).
 */
function mapImageUri(uri, querystring) {
  var match = uri.match(/^\/api\/0\.1\/map_image\/([^/]+)\/$/);
  var id = match && match[1];

  if (uri === "/api/0.1/map_image/" && querystring.election_id) {
    id = querystring.election_id.value;
  } else if (uri === "/api/0.1/map_image/" || uri === "/api/0.1/current_map_image/") {
    return "/api/0.1/current_map_image.png";
  }

  // The old API read "012" as election 12; the files have no leading zeros.
  return /^\d+$/.test(id) ? "/api/0.1/map_image/" + id.replace(/^0+(?=\d)/, "") + ".png" : null;
}

function handler(event) {
  var request = event.request;
  var uri = request.uri;

  // 1. Only Cloudflare knows the secret header (round 146).
  var header = request.headers[ORIGIN_HEADER_NAME];
  if (!header || header.value !== ORIGIN_HEADER_VALUE) {
    return { statusCode: 403, statusDescription: "Forbidden" };
  }

  // 2. The old API addresses for map images (doc 15 §4.3).
  if (uri.indexOf("/api/") === 0) {
    var image = mapImageUri(uri, request.querystring);
    if (image) {
      request.uri = image;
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

    // These go back through Cloudflare to reach Django, and Cloudflare
    // refuses (error 1000) an X-Forwarded-For over 100 characters. CloudFront
    // always forwards that header, so start it afresh.
    if (DJANGO.indexOf(uri) !== -1) {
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
