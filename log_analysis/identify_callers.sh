#!/usr/bin/env bash
# Identify who's behind the unexplained /api/0.1 callers in the nginx logs (doc 15 §4.3):
# the `node` script calling polling_places/search/ and the Monibot monitor.
#
# For each caller: its top client IPs (X-Forwarded-For, the real IP behind Cloudflare), the owner of
# each IP from whois, the query shapes (values hidden), one full example URL, and first/last seen.
#
# The output contains IP addresses: read it yourself, don't paste it. Report back only who it is.
#
# Usage: bash log_analysis/identify_callers.sh access.log [more.log ...]   (.gz files fine)

set -euo pipefail
[ $# -ge 1 ] || { echo "usage: $0 access.log [more.log ...]" >&2; exit 1; }
command -v whois >/dev/null || echo "note: whois not installed (macOS has it; Debian/Ubuntu: apt install whois)" >&2

logs() { gzip -cdf "$@"; }

# First N lines, reading all the input: `head` stops early, which pipefail treats as a failure.
first() { awk -v n="$1" 'NR <= n'; }

# The times in the log lines on stdin, as sortable "yyyymmddhh:mm:ss<tab>original", in order.
# The files can be given in any order, so first and last seen can't rely on it.
times() {
  awk -F'[][]' '{split($2,t,"[/: ]"); m=(index("JanFebMarAprMayJunJulAugSepOctNovDec",t[2])+2)/3;
    printf "%s%02d%s%s:%s:%s\t%s\n",t[3],m,t[1],t[4],t[5],t[6],$2}' | sort
}

# Real client IP: first entry of X-Forwarded-For (last quoted field), else $remote_addr.
client_ip() { awk -F'"' '{x=$(NF-1); split(x,a,/, */); ip=a[1]; if (ip=="" || ip=="-") {split($0,b," "); ip=b[1]}; print ip}'; }

owner() {
  whois "$1" 2>/dev/null \
    | grep -iE '^(orgname|org-name|organization|owner|netname|descr|country):' \
    | awk -F: '{gsub(/^[ \t]+/,"",$2); if ($2!="" && !seen[$2]++) printf "%s; ", $2}' \
    | cut -c1-160
}

report() {
  local title=$1 pattern=$2; shift 2
  echo "=================================================================="
  echo "$title"
  echo "=================================================================="
  local tmp; tmp=$(mktemp)
  logs "$@" | grep -E "$pattern" > "$tmp" || true
  local n; n=$(wc -l < "$tmp" | tr -d ' ')
  echo "Requests: $n"
  [ "$n" -gt 0 ] || { rm -f "$tmp"; return; }
  echo "First seen: $(times < "$tmp" | first 1 | cut -f2)"
  echo "Last seen:  $(times < "$tmp" | tail -1 | cut -f2)"
  echo
  echo "Top client IPs and their owners:"
  client_ip < "$tmp" | sort | uniq -c | sort -rn | first 5 | while read -r count ip; do
    printf '  %8s  %-40s %s\n' "$count" "$ip" "$(owner "$ip")"
  done
  echo
  echo "Query shapes (values hidden):"
  awk '{print $7}' "$tmp" | sed -E 's/=[^&]*/=…/g' | sort | uniq -c | sort -rn | first 10 | sed 's/^/  /'
  echo
  echo "Example URL:"
  head -1 "$tmp" | awk '{print "  " $7}'
  echo
  rm -f "$tmp"
}

report "polling_places/search/ from the 'node' script" 'polling_places/search/[^"]*" [0-9]+ [^ ]+ "[^"]*" "node"' "$@"
report "polling_places/search/ with an empty user agent (2023 to mid-2025)" 'polling_places/search/[^"]*" [0-9]+ [^ ]+ "-" "-"' "$@"
report "Monibot" '"Monibot"' "$@"
