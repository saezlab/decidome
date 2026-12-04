"""The display item that sets the decision model against three frontier language models: Fig. fig:one
(brief_fig1.pdf).

a, b, accuracy against cost and against time, SIGNOR on the 95 ProClaim-eval statements and connectomeDB2025 on its
test half, each language model with the prompt the analysis chose for it (figures/cost_accuracy.py), with the legend
and the note on Claude Opus 5.5 under them; c, confidence and accuracy over all 1,811 statements, and d, confidence by
agreement on connectomeDB2025 (figures/rejection_calibration.py, `confidence_panels`, drawn before with the
supplementary figure of rejection curves).

Draws panels a and b into outputs/figures/panels/ and puts the display item together as figures/brief_fig1.json lays it
out (figures/compose.py).

    python -m figures.display_language_models
"""

from figures import cost_accuracy
from figures.compose import compose


def main():
    cost_accuracy.main()
    compose("brief_fig1.json")


if __name__ == "__main__":
    main()
