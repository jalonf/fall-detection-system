"""Application package.

This file runs before any other module, so the TensorFlow log level is set before MediaPipe
and TensorFlow are loaded (they only read it when they are imported).
"""

import os

# 2 = hide the INFO and WARNING messages of TensorFlow (like the oneDNN one).
# setdefault keeps the value if the user already set it.
os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")
