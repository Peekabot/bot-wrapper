#!/bin/sh
# seed_specs.sh - load Asa's build reference numbers into the local RAG store.
# Run from the repo folder:  sh seed_specs.sh
# bot_wrapper.py always exits 0 (it prints errors as text), so each ingest's
# output is checked and the script stops loudly on the first failure.
# Single quotes below keep the dollar signs literal.

set -eu

PY=${PYTHON:-python3}

if [ "${FORCE:-0}" != "1" ] && "$PY" bot_wrapper.py stats | grep -Eq ': [1-9]'; then
  echo "The database already has chunks; seeding again would duplicate them." >&2
  echo "Delete it (rm mc_rag_domains.db) or run: FORCE=1 sh seed_specs.sh" >&2
  exit 2
fi

ingest() {
  domain=$1; source=$2; text=$3
  out=$("$PY" bot_wrapper.py ingest "$domain" "$source" "$text") || {
    echo "FAILED: ingest $domain/$source (python exited non-zero)" >&2
    exit 1
  }
  case "$out" in
    "stored in $domain/$source "*) echo "$out" ;;
    *) echo "FAILED: ingest $domain/$source -> $out" >&2; exit 1 ;;
  esac
}

ingest notes capital_costs 'Capital Region NY build cost per sq ft: ADU $230-$420 per sq ft; home addition $150-$320 per sq ft; sunroom $101-$177 per sq ft; detached garage $41-$62 per sq ft.'
ingest notes shed_benchmark '12x16 Mohawk Valley shed costs $6,599. A 12x16 6x6 post-and-beam shell is about $1,985 raw materials (~$10 per sq ft) or $3,000-$4,500 dried in, roughly 4,000 lb total.'
ingest systems frost_depth 'Albany NY frost depth is 48 inches for footings. NY exempts freestanding accessory structures of 600 sq ft or less from frost-protected footings.'
ingest systems permit_threshold 'Albany and Saratoga building permit threshold for detached accessory structures is 144 sq ft.'
ingest systems cassette_weight 'Thin brick on mesh weighs about 8-10 lb per sq ft, so a 4x8 brick cassette is about 250-350 lb. Never lift bare cement board; use a rigid framed cassette (cement board on stud frame). A raw brick pallet weighs 2,200-2,500 lb.'
ingest systems foundation_pylons 'Foundation uses poured concrete Sonotube pylons with standoff post bases; skirt slip gap 2-3 inches above frost-heave gravel with flashing.'
ingest notes carbon_black_mix 'Carbon-black cement supercapacitor bench mix: OPC plus 4-5% carbon black, 0.45 water-cement ratio, 2x2, 4x4 and 6x6 inch plates 3/8 inch thick, 1M KCl electrolyte, coffee-filter separator, 316 stainless mesh or graphite collectors, 1.0 V max per cell.'

echo "Seeded 7 chunks. Try: python3 bot_wrapper.py stats"
