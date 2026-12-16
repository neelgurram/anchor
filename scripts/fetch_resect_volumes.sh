#!/usr/bin/env bash
# Fetch the RESECT volumes Amendment C needs (pre-resection US + T1 + FLAIR MRI, NIfTI; ~1.0 GB)
# from the official archive (DOI 10.11582/2017.00004, CC BY 4.0) and verify each MD5.
set -u
cd "$(dirname "$0")/../data" && mkdir -p resect_volumes && cd resect_volumes
BASE="https://data.archive.sigma2.no/dataset/5686d8fa-2003-4837-8e66-8e887fabe21e/download"
curl -s -L -A "anchor-research-fetch/1.0" -o toc.csv "$BASE/table_of_contents_10.11582_2017.00004.csv"
grep '^https' toc.csv | awk -F' \\| ' '$3 ~ /^RESECT\/NIFTI\// && $3 ~ /(-T1|-FLAIR|-US-before)\.nii\.gz$/ {print $1"\t"$3"\t"$5"\t"$7}' | tr -d ' ' > manifest.txt
ok=0; bad=0
while IFS=$'\t' read -r url rel size md5; do
  dest="${rel#RESECT/NIFTI/}"; mkdir -p "$(dirname "$dest")"
  [ -f "$dest" ] && [ "$(md5sum "$dest" | cut -d' ' -f1)" = "$md5" ] || curl -s -L --retry 3 -A "anchor-research-fetch/1.0" -o "$dest" "$url"
  if [ "$(md5sum "$dest" | cut -d' ' -f1)" = "$md5" ]; then ok=$((ok+1)); else bad=$((bad+1)); echo "BAD $dest"; fi
done < manifest.txt
echo "verified $ok, failed $bad"
