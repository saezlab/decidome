"""The display item on raising the decision model's accuracy and checking text-mined interactions: Fig. fig:two
(brief_fig2.pdf).

a, the decision model's accuracy with each step of its prompt (figures/steps_panel.py); b, all available text against
passages (figures/passages_panel.py); c, the abstract alone against the paper, without SIGNOR's synthetic false
statements (figures/abstract_paper_panel.py); d and e, the expert-reviewed interactions and the ranking against the
expert (figures/indra_belief.py, `review_panels`, drawn before with the supplementary figure on INDRA belief).

Draws the three panels into outputs/figures/panels/ and puts the display item together as figures/brief_fig2.json
lays it out (figures/compose.py).

    python -m figures.display_accuracy_interactions
"""

from figures import abstract_paper_panel, passages_panel, steps_panel
from figures.compose import compose


def main():
    for panel in (steps_panel, passages_panel, abstract_paper_panel):
        panel.main()
    compose("brief_fig2.json")


if __name__ == "__main__":
    main()
