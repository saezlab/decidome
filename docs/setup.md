# Setup

[Back to the README](../README.md) · next: [level a](level-a-paper.md)

## What you need

For level a: a laptop (macOS or Linux); [uv](https://docs.astral.sh/uv/), which brings its own Python 3.12 when none
is found; and Graphviz (`brew install graphviz` on macOS, `apt install graphviz` on Debian or Ubuntu), which lays out
two Supplementary Figures. Network is needed for `make setup` only. Installation is with uv only. Levels b and c need
more (network, a CUDA GPU, model endpoints): their guides say what, target by target.

## Install

```
make setup            # level a: .venv/ from uv.lock
make setup-rebuild    # level b: adds torch, transformers, nltk and its sentence data, openpyxl, umap-learn
make setup-models     # level c: adds the Anthropic SDK and the tokenizers package
```

`uv.lock` pins every package to the version the paper's results were computed with. `make setup` warns if Graphviz is
missing; `make paper` then stops at the figures. The decision models are served from environments of their own
([serving/README.md](../serving/README.md)).

Levels b and c read their settings (Europe PMC's base URL, SIGNOR's export, model files, endpoints and keys) from the
environment, else from `settings.env` at the repository's root: copy `settings.example.env`, which lists and explains
every setting, all empty. Level a needs none.

## Where the commands write

Inside the repository, only `outputs/` and `work/`. Outside it, only uv's caches (its Python and its packages) and, at
level b, the Hugging Face cache (the MedCPT model).

## Commands outside the Makefile

Any module runs in the same environment without the Makefile, for example `uv run python -m analysis --help`. The
Makefile sets three things that such a command must then set itself:

- **Caches.** `MPLCONFIGDIR=work/cache/matplotlib` and `PYTENSOR_FLAGS=base_compiledir=work/cache/pytensor` keep
  matplotlib's and PyTensor's caches in the repository; without them they go to your home folder.
- **nltk's sentence data** (level b, for the passages). `make setup-rebuild` puts it in `work/nltk_data`, and
  `NLTK_DATA=work/nltk_data` tells nltk where it is.
- **macOS 26 and later.** PyTensor 2.38, the pinned version behind the Bayesian models of `analysis/fulltext.py`,
  compiles with a linker flag that Apple's current toolchain rejects (`ld: library 'd64' not found`). The Makefile
  detects this and gives PyTensor a compiler wrapper that drops the flag; the numbers are the same. Outside the
  Makefile, add the wrapper yourself:
  `PYTENSOR_FLAGS="base_compiledir=work/cache/pytensor,cxx=$PWD/tools/macos/clang++"`.

## Tested versions and measured times

Level a is tested on macOS (Apple silicon, uv 0.5.29) and on Linux (x86-64, uv 0.10.2), where it passes on a machine
without Arial or poppler; levels b and c on Linux with CUDA (uv 0.10.2). The setup scripts of the decision models need
uv 0.9.4 or later ([serving/README.md](../serving/README.md)).

| Step | Laptop (Apple M-series) | Linux cluster node (x86-64, 8 cores) |
|---|---|---|
| `make setup` | 2 min 14 s with an empty uv cache, about 1 s with a filled one | |
| `make paper` | 5 min 4 s | 5 min 41 s |
| `make check` | 1 min 28 s | 1 min 31 s |
| `make setup-rebuild` | | 83 s with an empty uv cache, 27 s with a filled one |
| `make setup-models` | | 1 s after `make setup-rebuild` |

The times of levels b and c are in their guides.
