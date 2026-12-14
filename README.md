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
```

Domains for `ingest`: network, security, systems, notes. The database (`mc_rag_domains.db`) is created in the folder you run from, so run commands from inside `bot-wrapper`.

Seeding twice would duplicate chunks, so `seed_specs.sh` refuses if the database already has chunks. To start over: `rm mc_rag_domains.db bot_state.db`, then seed again (or `FORCE=1 sh seed_specs.sh`).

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
sh run_ladder.sh    # 8 test files, stops at the first failure
```

The LLM tests skip cleanly when Ollama is not running. Set `OLLAMA_URL` to point at an Ollama server if you have one.
