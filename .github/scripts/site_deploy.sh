#!/usr/bin/env bash
# Upload a built public-redesign site to its S3 site bucket (doc 15 §4.1, §7.4; doc 20 D7).
#
# Usage: site_deploy.sh <build dir> <bucket>
#   e.g. site_deploy.sh public-redesign/build demsausage-site-staging
#
# Order matters so an open tab on the previous build keeps working (round 158):
#   1. hashed assets (assets/), cached for a year;
#   2. every other file except index.html (the unhashed files from public/ and 404.html), short cache;
#   3. index.html last, revalidated on every request;
#   4. delete keys that are both missing from this build and older than 30 days.
# No cache purge: the headers do the work.
set -euo pipefail

build_dir="${1:?build dir}"
bucket="${2:?bucket}"

# Doc 15 §4.1's cache classes. Never s-maxage, must-revalidate or no-cache: they switch off serving stale.
immutable="public, max-age=31536000, immutable"
short="public, max-age=5, stale-while-revalidate=30, stale-if-error=86400"
html="public, max-age=0, stale-if-error=86400"

# Vite writes every hashed file under assets/ and copies public/ to the build root unhashed.
aws s3 cp "$build_dir/assets" "s3://$bucket/assets" --recursive --cache-control "$immutable"
aws s3 cp "$build_dir" "s3://$bucket" --recursive --exclude "assets/*" --exclude "index.html" --cache-control "$short"
aws s3 cp "$build_dir/index.html" "s3://$bucket/index.html" --cache-control "$html"

# Round 158: only delete a key that is missing from this build AND older than 30 days, so an open
# tab never hits a missing chunk, and a file still in the build is never deleted however old.
# Timestamps are compared as text: both sides are UTC ISO 8601 and the cutoff is a prefix of the same format.
cutoff="$(date -u -d '30 days ago' +%Y-%m-%dT%H:%M:%S)"
current="$(cd "$build_dir" && find . -type f | sed 's|^\./||' | sort)"

aws s3api list-objects-v2 --bucket "$bucket" --output json \
	| jq -r '.Contents // [] | .[] | [.Key, .LastModified] | @tsv' \
	| while IFS=$'\t' read -r key modified; do
		if [[ "$modified" < "$cutoff" ]] && ! grep -qxF -- "$key" <<<"$current"; then
			aws s3 rm "s3://$bucket/$key" </dev/null
		fi
	done
