#!/usr/bin/env bash
# One language model on the test halves and on ProClaim-eval (no GPU):
#   MODEL=<claude-opus-5-5|gpt-6.1-sol|glm-5.3|glm-5.3-ebi> bash serving/jobs/chat_model_test.sh
# On the test halves, Claude Opus 5.5 and GPT-6.1 sol answer the plain question and the optimised prompt, GLM-5.3 the
# optimised prompt only, as in the paper; on the 95 ProClaim-eval statements every model answers both (skipped, with a
# note, when work/statements/proclaim.jsonl is not built: make statements). glm-5.3-ebi is GLM-5.3's second run, whose
# tokens give its cost: the optimised prompt on the test halves only, on a server that counts the reasoning tokens
# (GLM_EBI_MODEL; verifier/models.py). Answers go to work/runs/<model>/; a second
# pass asks again for the statements whose request failed (a statement the model left unanswered is recorded as
# NO_ANSWER and not asked again). Endpoints, keys and model ids come from the settings: Claude Opus 5.5 through an
# Anthropic Messages API endpoint and GLM-5.3 through an OpenAI chat-completions endpoint (CHAT_GATEWAY_URL,
# CHAT_GATEWAY_KEY), GPT-6.1 sol through an OpenAI chat-completions endpoint (BEDROCK_OPENAI_URL,
# AWS_BEARER_TOKEN_BEDROCK); CLAUDE_OPUS_MODEL, GPT_SOL_MODEL, GLM_MODEL and GLM_EBI_MODEL give a provider's own id for
# the model (default: the paper's ids). Claude's run used the Anthropic SDK 0.77.0 (make setup-models). Paper's times on
# the test halves: Claude Opus 5.5 43 min, GPT-6.1 sol 38 min, GLM-5.3 about 5 h, its second run about 3 h. Answers are
# not exactly repeatable (no sampling settings for these models).
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../common.sh"
MODEL=${MODEL:?set MODEL to claude-opus-5-5, gpt-6.1-sol, glm-5.3 or glm-5.3-ebi}
PROCLAIM=yes
case $MODEL in
    claude-opus-5-5) require CHAT_GATEWAY_URL CHAT_GATEWAY_KEY
                     echo "anthropic SDK $("$PYTHON" -c 'import anthropic; print(anthropic.__version__)') (the paper's run: 0.77.0)"
                     SIGNOR=plain,optimized CDB=plain,guideline_passages ;;
    gpt-6.1-sol) require BEDROCK_OPENAI_URL AWS_BEARER_TOKEN_BEDROCK; SIGNOR=plain,optimized CDB=plain,guideline_passages ;;
    glm-5.3) require CHAT_GATEWAY_URL CHAT_GATEWAY_KEY; SIGNOR=optimized CDB=guideline_passages ;;
    glm-5.3-ebi) require CHAT_GATEWAY_URL CHAT_GATEWAY_KEY; SIGNOR=optimized CDB=guideline_passages PROCLAIM=no ;;
    *) echo "MODEL must be a language model: claude-opus-5-5, gpt-6.1-sol, glm-5.3 or glm-5.3-ebi" >&2; exit 2 ;;
esac
cd "$ROOT"
for pass in 1 2; do
    echo "### $MODEL, test halves, pass $pass ($(date -u +%FT%TZ))"
    "$PYTHON" -m verifier run --model "$MODEL" --split test --benchmarks signor --methods "$SIGNOR"
    "$PYTHON" -m verifier run --model "$MODEL" --split test --benchmarks cdb --methods "$CDB"
    if [ "$PROCLAIM" = no ]; then
        :
    elif [ -f work/statements/proclaim.jsonl ]; then
        "$PYTHON" -m verifier run --model "$MODEL" --split test --benchmarks proclaim --methods plain,optimized
    else
        echo "ProClaim-eval not asked: work/statements/proclaim.jsonl is not built (make statements)"
    fi
done
"$PYTHON" -m verifier report --model "$MODEL" --split test --name "$MODEL" > /dev/null
echo "done $(date -u +%FT%TZ): answers in work/runs/$MODEL/"
