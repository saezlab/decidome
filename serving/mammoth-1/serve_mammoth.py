"""Serve baselabs/mammoth-1 on the System One route:  python serve_mammoth.py <model dir> <host> <port>

The engine is the one the repository's own engine builds, DecisionEngine(model, device), which reads the checkpoint's
readout.json and config.json, behind OneJev's own server app (POST /v1/systemone, GET /health). `qev serve` is not
used: for a checkpoint with a vision tower it picks the multimodal engine, which the repository's serve.patch does not
cover. The longest request accepted is the model card's maximum sequence length, 16,384 tokens (the engine's default is
32,768); a longer one is refused with HTTP 422, never truncated, and the verifier cuts the evidence to fit.
"""
import sys

import uvicorn
from qev.engine import DecisionEngine
from qev.server import create_app

model, host, port = sys.argv[1], sys.argv[2], int(sys.argv[3])
engine = DecisionEngine(model, device="cuda:0", max_branch_tokens=16_384)
print("engine:", engine.info, flush=True)
uvicorn.run(create_app(engine, model_name="mammoth-1"), host=host, port=port, log_level="warning")
