#!/usr/bin/env python3
"""
build_cistrometax_inputs.py

Reads a ReMap-filtered TF-ChIP-Metadata.txt file, fetches GEO XMLs for all
GSE accessions, and produces the four JSON files required by CistromeMetaX:
  - gsm_ids.json
  - gsm_to_gse.json
  - gsm_paths.json
  - gse_paths.json
"""

import argparse
import json
import os
import time
import requests
import pandas as pd
from pathlib import Path


GEO_XML_URL = "https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc={acc}&targ=self&form=xml&view=full"
GEO_GSM_LIST_URL = "https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc={gse}&targ=gsm&form=text&view=brief"


def fetch_gsm_ids_for_gse(gse_id: str) -> list[str]:
    """Fetch the list of GSM IDs associated with a GSE accession."""
    url = GEO_GSM_LIST_URL.format(gse=gse_id)
    resp = requests.get(url, timeout=30)
    resp.raise_for_status()
    gsm_ids = []
    for line in resp.text.splitlines():
        line = line.strip()
        if line.startswith("!Sample_geo_accession"):
            gsm_id = line.split("=")[-1].strip()
            if gsm_id.startswith("GSM"):
                gsm_ids.append(gsm_id)
    return gsm_ids


def download_xml(acc: str, out_path: Path) -> bool:
    """Download GEO XML for a GSM or GSE accession. Returns True on success."""
    if out_path.exists():
        print(f"  [skip] {acc} already downloaded")
        return True
    url = GEO_XML_URL.format(acc=acc)
    try:
        resp = requests.get(url, timeout=60)
        resp.raise_for_status()
        out_path.write_text(resp.text, encoding="utf-8")
        print(f"  [ok]   {acc} -> {out_path}")
        return True
    except Exception as e:
        print(f"  [fail] {acc}: {e}")
        return False


def main():
    parser = argparse.ArgumentParser(description="Build CistromeMetaX input JSONs from ReMap metadata.")
    parser.add_argument("--metadata", required=True,
                        help="Path to TF-ChIP-Metadata.txt")
    parser.add_argument("--xml-dir", default="geo_xml",
                        help="Directory to store downloaded XML files (default: geo_xml/)")
    parser.add_argument("--out-dir", default="cistrometax_inputs",
                        help="Directory to write the four JSON files (default: cistrometax_inputs/)")
    parser.add_argument("--delay", type=float, default=0.4,
                        help="Seconds to wait between NCBI requests (default: 0.4)")
    parser.add_argument("--limit", type=int, default=None,
                        help="Only process this many unique GSE accessions (for testing)")
    args = parser.parse_args()

    xml_dir = Path(args.xml_dir)
    out_dir = Path(args.out_dir)
    xml_dir.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)

    # --- Load and filter ReMap entries ---
    df = pd.read_csv(args.metadata, sep="\t", low_memory=False)
    remap = df[df["db"] == "ReMap"].copy()
    print(f"Found {len(remap)} ReMap entries")

    # Only GSE accessions have GEO XMLs; skip ENCODE (ENCSR...) entries
    gse_remap = remap[remap["experiment"].str.startswith("GSE")]
    enc_remap = remap[~remap["experiment"].str.startswith("GSE")]
    print(f"  GSE-backed entries : {len(gse_remap)}")
    print(f"  ENCODE entries (skipped): {len(enc_remap)}")

    unique_gses = gse_remap["experiment"].unique().tolist()
    if args.limit:
        unique_gses = unique_gses[:args.limit]
        print(f"  Limiting to {args.limit} GSEs for this run")
    print(f"  Unique GSE accessions: {len(unique_gses)}\n")

    # --- Fetch GSM IDs and download XMLs ---
    gsm_to_gse = {}   # GSM -> [GSE, ...]
    gsm_paths  = {}   # GSM -> path to XML
    gse_paths  = {}   # GSE -> path to XML

    for gse in unique_gses:
        print(f"Processing {gse}...")

        # Download GSE XML
        gse_xml = xml_dir / f"{gse}.xml"
        download_xml(gse, gse_xml)
        gse_paths[gse] = str(gse_xml)
        time.sleep(args.delay)

        # Get GSM list for this GSE
        try:
            gsm_ids = fetch_gsm_ids_for_gse(gse)
        except Exception as e:
            print(f"  [fail] Could not fetch GSM list for {gse}: {e}")
            time.sleep(args.delay)
            continue
        print(f"  Found {len(gsm_ids)} GSMs")
        time.sleep(args.delay)

        # Download each GSM XML
        for gsm in gsm_ids:
            gsm_xml = xml_dir / f"{gsm}.xml"
            download_xml(gsm, gsm_xml)
            gsm_paths[gsm] = str(gsm_xml)

            if gsm not in gsm_to_gse:
                gsm_to_gse[gsm] = []
            if gse not in gsm_to_gse[gsm]:
                gsm_to_gse[gsm].append(gse)

            time.sleep(args.delay)

    # --- Write JSON files ---
    gsm_ids_list = sorted(gsm_to_gse.keys())

    with open(out_dir / "gsm_ids.json", "w") as f:
        json.dump(gsm_ids_list, f, indent=2)

    with open(out_dir / "gsm_to_gse.json", "w") as f:
        json.dump(gsm_to_gse, f, indent=2)

    with open(out_dir / "gsm_paths.json", "w") as f:
        json.dump(gsm_paths, f, indent=2)

    with open(out_dir / "gse_paths.json", "w") as f:
        json.dump(gse_paths, f, indent=2)

    print(f"\nDone!")
    print(f"  {len(gsm_ids_list)} GSMs written to {out_dir}/")
    print(f"  {len(gse_paths)} GSEs written to {out_dir}/")
    print(f"\nRun CistromeMetaX with:")
    print(f"  geoMX-extract --mode both \\")
    print(f"    --gsm-ids {out_dir}/gsm_ids.json \\")
    print(f"    --gsm-to-gse {out_dir}/gsm_to_gse.json \\")
    print(f"    --gsm-paths {out_dir}/gsm_paths.json \\")
    print(f"    --gse-paths {out_dir}/gse_paths.json \\")
    print(f"    --model anthropic:claude-sonnet-4-5-20250929 \\")
    print(f"    -o results.json")


if __name__ == "__main__":
    main()
