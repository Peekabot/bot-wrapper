# bot-wrapper

Tiny offline RAG bot: a Python dispatcher over SQLite FTS5 with four partitions (network, security, systems, notes). It retrieves with a small MCMC sampler and falls back to keyword scoring when Ollama is not running. Standard library only, no pip installs. Needs Python 3.10+ with SQLite FTS5.

Pre-loaded spec sheet (`seed_specs.sh`): Capital Region build costs, 12x16 shed benchmark, Albany frost depth, 144 sq ft permit threshold, brick cassette weights, Sonotube pylon foundation notes, carbon-black cement bench mix.

## iSH setup (iPhone)

```sh
apk add python3 git      # skip if already installed
git clone https://github.com/Peekabot/bot-wrapper
cd bot-wrapper
sh seed_specs.sh         # loads 7 spec chunks, stops loudly if any ingest fails
python3 bot_wrapper.py stats
python3 bot_wrapper.py rag "frost depth and permit sq ft threshold"
```

## Commands

```sh
python3 bot_wrapper.py stats                       # chunk counts per partition
python3 bot_wrapper.py rag "ADU cost per sq ft"    # ask a question
python3 bot_wrapper.py ingest notes my_note "any text you want to find later"
python3 bot_wrapper.py history                     # last 5 runs
python3 bot_wrapper.py search "frost depth"        # raw bm25 scores, all domains
```

Domains for `ingest`: network, security, systems, notes. The database (`mc_rag_domains.db`) is created in the folder you run from, so run commands from inside `bot-wrapper`.

Seeding twice would duplicate chunks, so `seed_specs.sh` refuses if the database already has chunks. To start over: `rm mc_rag_domains.db bot_state.db`, then seed again (or `FORCE=1 sh seed_specs.sh`).

## search: raw scores

```sh
python3 bot_wrapper.py search "frost depth"   # every domain, raw bm25 score + snippet
```

`search` looks in all four partitions (network, security, systems, notes), not only the two the router picks for `rag`. Each hit is one line: the raw SQLite `bm25` score to 2 decimals, `domain/source`, then a short excerpt with the matched words in [brackets]. Hits are sorted best first. In SQLite, bm25 scores are negative and **more negative means a stronger match**. The first lines show the query and which domains the router would have picked, so you can compare routing with what actually matched. Unlike `rag`, `search` does not fall back to unrelated rows: if nothing matches it says `no matches in any domain`. An empty query prints the usage line.

## Plain-English questions

`search` and `rag` clean up a question before searching:

1. **Filler words are dropped**: a, the, is, do, how, what, for, in, of, and so on. The list is `STOPWORDS` in `bot_wrapper.py`. The 8-word limit is applied after this, so filler words no longer push real words out.
2. **Word forms are matched**: deep/deeper also looks for depth, heavy for weight, costs for cost, permits for permit, footing for footings. See `WORD_FORMS`.
3. **A few synonyms are added**: square foot/feet becomes sq ft, price also looks for cost, shed and garage also look for accessory structure, and footing and foundation look for each other. See `SYNONYMS`.

Both tables are short on purpose. Add a line when a question misses a note you expected. If a question is only filler words ("what is the"), the original words are searched so nothing crashes. Stored notes are not changed, so no reseed is needed after `git pull`.

```sh
python3 bot_wrapper.py search "do I need a permit for a small shed"   # permit_threshold first
python3 bot_wrapper.py search "how deep does the frost go"            # matches depth
```

## Update

```sh
cd bot-wrapper && git pull
```

Your database is ignored by git, so pulling never touches it. If `seed_specs.sh` changed, reseed from scratch (`rm mc_rag_domains.db`, then `sh seed_specs.sh`).

## No git? Use curl or wget

```sh
mkdir bot-wrapper && cd bot-wrapper
B=https://raw.githubusercontent.com/Peekabot/bot-wrapper/main
for f in bot_wrapper.py seed_specs.sh; do wget -q -O $f $B/$f; done   # or: curl -fsSL -o $f $B/$f
sh seed_specs.sh
python3 bot_wrapper.py rag "cassette weight lb"
```

## Tests

```sh
sh run_ladder.sh    # 9 test files, stops at the first failure
```

The LLM tests skip cleanly when Ollama is not running. Set `OLLAMA_URL` to point at an Ollama server if you have one.
