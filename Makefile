# Three levels of reproduction (README.md; one guide per level in docs/):
#   a  make setup paper check     every table, figure and number of the paper from the shipped answers (no network)
#   b  make setup-rebuild ...     the evidence and the benchmarks rebuilt from their public sources
#   c  make setup-models ...      the models run again (GPU servers, language-model APIs)
# Every command runs from the repository root through uv (https://docs.astral.sh/uv/). `make help` lists the targets.

UV ?= uv
RUN := $(UV) run --locked
OFFLINE := $(RUN) --offline
MANUSCRIPT ?=

# keep every cache inside the repository's work/ folder (git ignores it), and no bytecode next to the code
export PYTHONDONTWRITEBYTECODE := 1
# PyTensor's compiler: its own choice, except on macOS toolchains whose linker rejects the -ld64 flag PyTensor adds,
# where it gets a wrapper that drops the flag (tools/macos/)
comma := ,
PYTENSOR_CXX := $(shell sh tools/macos/pytensor_cxx.sh)
export PYTENSOR_FLAGS := base_compiledir=$(CURDIR)/work/cache/pytensor$(if $(PYTENSOR_CXX),$(comma)cxx=$(PYTENSOR_CXX))
export MPLCONFIGDIR := $(CURDIR)/work/cache/matplotlib
export NLTK_DATA := $(CURDIR)/work/nltk_data

.PHONY: help setup paper proclaim-labels numbers tables figures prompt-notes check test scan check-numbers \
        check-tables check-figures check-prompts clean \
        setup-rebuild snapshot texts texts-benchmarks statements passages cdb-source cdb-build hgnc indra-data \
        drift signor-construction \
        setup-models replay rerun-glide rerun-later rerun-decision-models rerun-chat-models rerun-timing \
        rerun-batching rerun-indra rerun-loop

help:
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | sed -E 's/:.*## /\t/' | expand -t 24

# ------------------------------------------------------------------------------------------- level a

setup: ## level a: the Python environment from uv.lock (needs network once), and a check for Graphviz
	$(UV) sync --locked
	@command -v dot >/dev/null || echo "WARNING: Graphviz's dot is not on the PATH, and make paper needs it for \
	two Supplementary Figures (supp_indra, ed_example): install Graphviz (brew install graphviz, or apt install graphviz)"

paper: proclaim-labels numbers figures prompt-notes ## level a: every number, table, figure and prompt note into outputs/

proclaim-labels: ## ProClaim-eval's labels, derived offline from the shipped archive into work/proclaim/
	$(OFFLINE) python -m build.proclaim labels

numbers: ## every analysis: outputs/results/*.json, the ledger outputs/numbers.json, the tables outputs/tables/
	$(OFFLINE) python -m analysis

tables: ## the Supplementary Tables again from outputs/results/ (python -m analysis writes them too)
	$(OFFLINE) python -m analysis.tables

figures: ## every figure: outputs/figures/*.pdf and .png
	$(OFFLINE) python -m figures

prompt-notes: ## the prompt blocks of the Supplementary Note on prompts, typeset from prompts/: outputs/prompt_notes/prompts.tex
	$(OFFLINE) python tools/prompt_notes.py

check: test scan check-numbers check-tables check-figures ## the tests and every comparison with the manuscript

test: ## unit and acceptance tests
	$(OFFLINE) pytest -q

scan: ## no keys, private paths or hosts in the tree; private words and patterns: tools/scan_release.py --help
	$(OFFLINE) python tools/scan_release.py

check-numbers: ## every number of the manuscript (reference/text_numbers.tsv) against the ledger
	$(OFFLINE) python tools/check_numbers.py $(if $(MANUSCRIPT),--manuscript $(MANUSCRIPT))

check-tables: ## outputs/tables/ against the manuscript's tables (reference/tables/)
	$(OFFLINE) python tools/check_tables.py

check-figures: ## outputs/figures/ against the manuscript's figures (reference/figures/) and the ledger
	$(OFFLINE) python tools/check_figures.py

check-prompts: ## the manuscript's prompt note against prompts/ (needs MANUSCRIPT=path/to/manuscript.tex)
	@$(if $(MANUSCRIPT),$(OFFLINE) python tools/prompt_notes.py --check $(MANUSCRIPT),echo "check-prompts: not run; \
	it needs the manuscript's source: make check-prompts MANUSCRIPT=path/to/manuscript.tex")

clean: ## remove outputs/ (work/ holds rebuilt data and downloads: remove it by hand)
	rm -rf outputs

# ------------------------------------------------------------------------------------------- level b

setup-rebuild: ## level b: the environment with torch, transformers, nltk; nltk's sentence splitter data
	$(UV) sync --locked --extra rebuild
	$(RUN) --extra rebuild python -m nltk.downloader -d $(NLTK_DATA) punkt_tab

snapshot: ## SIGNOR step 1: every candidate paper from Europe PMC (SIGNOR_EXPORT; hours on the public API)
	$(RUN) --extra rebuild python -m build.signor.freeze freeze

texts: proclaim-labels ## every set's titles, abstracts and full texts into work/texts/ (needs the snapshot)
	$(RUN) --extra rebuild python -m build.texts all

texts-benchmarks: ## the two benchmarks' texts only, without SIGNOR's export: SIGNOR's papers fetched anew
	$(RUN) --extra rebuild python -m build.texts signor --fetch
	$(RUN) --extra rebuild python -m build.texts cdb

statements: proclaim-labels ## the ProClaim-eval and excluded-record statements, from work/texts/
	$(RUN) --extra rebuild python -m build.excluded statements
	$(RUN) --extra rebuild python -m build.proclaim aliases
	$(RUN) --extra rebuild python -m build.proclaim statements

passages: ## MedCPT passages of every set into work/passages/ (a CUDA GPU; GLIDE_TOKENIZER)
	$(RUN) --extra rebuild python -m build.passages all

cdb-source: ## connectomeDB2025's Supplementary Tables and the Introduction's statistics
	$(RUN) --extra rebuild python -m build.cdb fetch
	$(RUN) --extra rebuild python -m build.cdb source-stats

cdb-build: ## the connectomeDB2025 benchmark from its tables, checked against data/cdb/
	$(RUN) --extra rebuild python -m build.cdb fetch
	$(RUN) --extra rebuild python -m build.cdb build
	$(RUN) --extra rebuild python -m build.cdb check

hgnc: ## HGNC's gene names into work/hgnc/
	$(RUN) --extra rebuild python -m build.hgnc fetch
	$(RUN) --extra rebuild python -m build.hgnc names

indra-data: ## INDRA's interactions, OmniPath and FamPlex for PLN and the ten genes, into work/
	$(RUN) --extra rebuild python -m build.famplex fetch
	$(RUN) --extra rebuild python -m build.famplex check
	$(RUN) --extra rebuild python -m build.omnipath fetch
	$(RUN) --extra rebuild python -m build.omnipath pool
	$(RUN) --extra rebuild python -m build.omnipath tables
	$(RUN) --extra rebuild python -m build.indra --all-genes fetch items tables pubmed embed neighbours check
	$(RUN) --extra rebuild python -m build.indra --gene PLN map

drift: ## what changed since the paper: every rebuild in work/ against the shipped files, into work/drift/
	$(RUN) --extra rebuild python -m build.drift all

signor-construction: ## SIGNOR steps 2-5 (the snapshot; one Anthropic-format endpoint for 3 models; new decoys)
	$(RUN) --extra rebuild --extra models python -m build.signor.candidates
	$(RUN) --extra rebuild --extra models python -m build.signor.papers --workers 8
	$(RUN) --extra rebuild --extra models python -m build.signor.decoys generate
	$(RUN) --extra rebuild --extra models python -m build.signor.decoys assemble
	$(RUN) --extra rebuild --extra models python -m build.excluded records

# ------------------------------------------------------------------------------------------- level c

setup-models: ## level c: the environment of level b, with the Anthropic SDK and the tokenizers package
	$(UV) sync --locked --extra rebuild --extra models

replay: ## every shipped answer rebuilt and answered from the recorded replies (no model; level b first)
	$(RUN) --extra models python -m verifier replay --all

rerun-glide: ## GLiDE on both test halves (starts its server on this GPU), compared with the shipped answers
	MODEL=glide bash serving/jobs/decision_model_test.sh
	$(RUN) --extra models python -m verifier compare --split test --out work/compare/glide results/answers/glide work/runs/glide

rerun-later: ## GLiDE: the two further methods on the test halves, each with its reference method (one GPU)
	bash serving/jobs/later_runs.sh
	$(RUN) --extra models python -m verifier compare --split test --out work/compare/glide_later results/answers/glide work/runs/glide_later

rerun-decision-models: ## mammoth-1 and pplx-decider-v1.1 on both test halves, one GPU each
	MODEL=mammoth-1 bash serving/jobs/decision_model_test.sh
	MODEL=pplx-decider-v1.1 bash serving/jobs/decision_model_test.sh

rerun-chat-models: ## the three language models on both test halves and ProClaim-eval (endpoints in settings.env)
	MODEL=claude-opus-5-5 bash serving/jobs/chat_model_test.sh
	MODEL=gpt-6.1-sol bash serving/jobs/chat_model_test.sh
	MODEL=glm-5.3 bash serving/jobs/chat_model_test.sh

rerun-timing: ## GLiDE's latency and capacity, one repeat (one GPU): REPEAT=1 HARDWARE="your GPU and server"
	REPEAT=$(REPEAT) HARDWARE="$(HARDWARE)" bash serving/jobs/timing_glide.sh

rerun-batching: ## GLiDE with one request per batch, and 500 repeated requests (one GPU)
	bash serving/jobs/batching_check.sh

rerun-indra: ## the verifier on PLN's sentences (one GPU; needs make indra-data)
	GENE=PLN bash serving/jobs/indra_gene.sh

rerun-loop: ## the self-improvement loop on SIGNOR (Claude Code, GLIDE_URLS, sources in work/reference/)
	$(RUN) --extra models python -m verifier.self_improvement.agent run signor
