"""The self-improvement loop: an agent proposes fixes to the guideline prompt from its failures on the training set;
code keeps a fix only when it raises accuracy on the validation set (`loop.py`), and runs the agent (`agent.py`)."""
