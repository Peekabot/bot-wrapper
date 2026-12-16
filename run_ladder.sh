# Full ladder, in order, stop on first failure
for f in test_runner.py test_store.py test_fts.py test_router.py \
         test_scorer.py test_mcmc.py test_e2e_fast.py test_e2e_llm.py \
         test_search.py; do
    echo "=== $f ==="
    python3 "$f" || { echo "STOPPED AT $f"; exit 1; }
done
