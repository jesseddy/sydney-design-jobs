#!/bin/bash
# One request to Workday's job search (Commonwealth Bank), printing what comes back.
URL="https://cba.wd3.myworkdayjobs.com/wday/cxs/cba/CommBank_Careers/jobs"
echo "== where this machine is (network owner):"
curl -s -m 10 https://ipinfo.io/org; echo
echo "== Workday job search (1 request):"
curl -s -m 30 -o body.txt -D headers.txt -w "status %{http_code}\n" \
  -H "User-Agent: sydney-design-jobs-tracker/0.1" -H "Accept: application/json" -H "Content-Type: application/json" \
  -X POST --data '{"appliedFacets":{},"limit":20,"offset":0,"searchText":""}' "$URL"
grep -iE "^(server|retry-after|x-ratelimit|x-rate|cf-|x-cdn|via|akamai|x-akamai|set-cookie|content-type|x-envoy|x-wd|x-workday|x-cache)" headers.txt | sed -E 's/(set-cookie: [^=]+=)[^;]{8}[^;]*/\1…/I'
echo "== first 300 characters of the reply:"
head -c 300 body.txt; echo
