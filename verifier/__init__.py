"""The verifier: the code that asks a model whether a paper supports a statement, as the study did.

A statement (`statements.py`) reaches a method (`methods.py`): the plain question or a guideline or optimised prompt
(`prompts.py`, files in `prompts/`), on the paper's full text, its MedCPT passages or its abstract alone
(`evidence.py`). The method builds one request, named text fields and named questions, and sends it to a model
(`models.py`): a decision model answers it directly (`decision_models.py`: GLiDE, mammoth-1, pplx-decider-v1.1), a
language model through a written-out prompt and a JSON reply (`language_models.py`: Claude Opus 5.5, GPT-6.1 sol,
GLM-5.3). Every request is cached by its content (`cache.py`), and every answer line carries a fingerprint of the
statement it answered (`runner.py`), so a run can be replayed from the caches and compared statement by statement.

    python -m verifier run --model glide --split train      # every method on the training statements
    python -m verifier report --model glide --split test     # accuracy and the paired steps, from the answers
    python -m verifier replay --all                          # rebuild every request, answer it from the caches
    python -m verifier compare results/answers/glide work/runs/glide --split train --out work/compare/glide
    python -m verifier.self_improvement.loop status signor   # the self-improvement loop's commands
    python -m verifier.timing run glide --repeat 1 --hardware "1x H200"

Endpoints and keys are read from `settings.env` only when a model client is built (`settings.py`); the shared core
that the analyses import (`scoring.py`, `answers.py`, `paths.py`) needs neither.
"""
