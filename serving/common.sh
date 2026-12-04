# Sourced by the serving and job scripts. Serves the paper's three decision models on a GPU machine and starts them
# inside a job:
#
#   serving/<model>/setup.sh          once: the model's weights at the paper's revision and its own server's environment
#   serving/<model>/serve.sh          the model's server in the foreground, on one GPU, at SERVE_HOST:SERVE_PORT
#   serving/check_server.sh URL NAME  the model card's example, and a 40,000-token request that must be refused (422)
#   serving/jobs/*.sh                 the paper's runs (test halves, timing, batching check, INDRA, passages), each
#                                     starting the server it needs on this machine's GPU; serving/jobs/slurm.sh runs
#                                     any of them as a batch job
#
# Every location comes from the settings: the environment, else settings.env at the repository root (or the file
# $VERIFIER_SETTINGS names), as the Python code reads them. Settings the scripts read:
#   GLIDE_MODEL_DIR, GLIDE_VENV                          GLiDE's weights and server code; its virtual environment
#   MAMMOTH_MODEL_DIR, MAMMOTH_VENV                      the same for mammoth-1
#   PPLX_DECIDER_MODEL_DIR, PPLX_DECIDER_VENV            the same for pplx-decider-v1.1
#   SERVE_HOST (default the loopback address), SERVE_PORT (default a free port)
#   CUDA_VISIBLE_DEVICES                                 the GPU a server uses (one GPU per server)
#   GLIDE_MAX_BATCH (16 as in the paper; 1 for the batching check), GLIDE_TOKEN_BUDGET (16384)
#   SERVING_CACHE                                        kernel and compiler caches (default work/serving/)
#   PYTHON                                               the Python that runs the verifier (default: the repository's
#                                                        uv environment, .venv/bin/python, when it exists; else python3)
# The servers have no authentication: keep SERVE_HOST on the loopback address unless the network is private.

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
export ROOT

# NAME=value lines of the settings file, for each NAME the environment does not set already.
load_settings() {
    local file=${VERIFIER_SETTINGS:-$ROOT/settings.env} line name value
    [[ -f $file ]] || return 0
    while IFS= read -r line || [[ -n $line ]]; do
        [[ $line =~ ^[[:space:]]*(#|$) ]] && continue
        [[ $line == *=* ]] || continue
        name=${line%%=*}
        name=${name//[[:space:]]/}
        value=${line#*=}
        value=${value#"${value%%[![:space:]]*}"}
        value=${value%"${value##*[![:space:]]}"}
        value=${value#\"}; value=${value%\"}; value=${value#\'}; value=${value%\'}
        if [[ -n $value && -z ${!name:-} ]]; then
            export "$name=$value"
        fi
    done < "$file"
}
load_settings

# The verifier runs in the repository's uv environment (make setup-models), so that the job uses the packages of
# uv.lock; python3 only when that environment does not exist.
if [[ -z ${PYTHON:-} ]]; then
    if [[ -x $ROOT/.venv/bin/python ]]; then PYTHON=$ROOT/.venv/bin/python; else PYTHON=python3; fi
fi
SERVE_HOST=${SERVE_HOST:-127.0.0.1}
SERVING_CACHE=${SERVING_CACHE:-$ROOT/work/serving}
export PYTHON SERVE_HOST SERVING_CACHE

require() {
    local name
    for name in "$@"; do
        [[ -n ${!name:-} ]] || { echo "set $name in settings.env (see settings.example.env) or the environment" >&2; exit 2; }
    done
}

free_port() {
    "$PYTHON" -c "import socket; s = socket.socket(); s.bind(('$SERVE_HOST', 0)); print(s.getsockname()[1])"
}

# wait_until_up URL PID LOG: until the server at URL answers /health with no status or status ok or ready (at most 30
# minutes; loading the weights takes minutes)
wait_until_up() {
    local url=$1 pid=$2 log=$3 body
    for _ in $(seq 1 180); do
        if body=$(curl -sf "$url/health" 2> /dev/null); then
            if ! grep -q '"status"' <<< "$body" || grep -qE '"status": ?"(ok|ready)"' <<< "$body"; then
                return 0
            fi
        fi
        kill -0 "$pid" 2> /dev/null || { echo "the server stopped while loading:" >&2; tail -40 "$log" >&2; exit 1; }
        sleep 10
    done
    echo "the server did not answer within 30 minutes:" >&2
    tail -40 "$log" >&2
    exit 1
}

# start_server <glide|mammoth-1|pplx-decider-v1.1>: start the model's server on this machine's GPU, in the background,
# wait until it answers, and export what the verifier needs to reach it (GLIDE_URLS, MAMMOTH_URLS or
# PPLX_DECIDER_URLS, and the tokeniser of a model with a short input limit). The server stops when the job exits.
start_server() {
    local name=$1
    SERVE_PORT=${SERVE_PORT:-$(free_port)}
    export SERVE_PORT
    SERVER_URL="http://$SERVE_HOST:$SERVE_PORT"
    mkdir -p "$ROOT/work/serving/logs"
    SERVER_LOG="$ROOT/work/serving/logs/${name}_$(date -u +%Y%m%dT%H%M%SZ).log"
    echo "starting $name at $SERVER_URL ($(date -u +%FT%TZ)); log $SERVER_LOG"
    bash "$ROOT/serving/$name/serve.sh" > "$SERVER_LOG" 2>&1 &
    SERVER_PID=$!
    trap 'kill "$SERVER_PID" 2> /dev/null || true' EXIT
    wait_until_up "$SERVER_URL" "$SERVER_PID" "$SERVER_LOG"
    case $name in
        glide) export GLIDE_URLS=$SERVER_URL ;;
        mammoth-1) export MAMMOTH_URLS=$SERVER_URL MAMMOTH_TOKENIZER=${MAMMOTH_TOKENIZER:-$MAMMOTH_MODEL_DIR/tokenizer.json} ;;
        pplx-decider-v1.1) export PPLX_DECIDER_URLS=$SERVER_URL PPLX_DECIDER_TOKENIZER=${PPLX_DECIDER_TOKENIZER:-$PPLX_DECIDER_MODEL_DIR/tokenizer.json} ;;
        *) echo "unknown model $name" >&2; exit 2 ;;
    esac
    echo "server up ($(date -u +%FT%TZ)): $(curl -sf "$SERVER_URL/health")"
}

stop_server() {
    kill "$SERVER_PID" 2> /dev/null || true
    wait "$SERVER_PID" 2> /dev/null || true
    trap - EXIT
}

gpu_info() {
    if command -v nvidia-smi > /dev/null; then
        nvidia-smi --query-gpu=index,name,memory.total,driver_version --format=csv
    fi
}
