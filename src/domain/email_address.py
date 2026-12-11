"""Rule for valid e-mail addresses (used by the forms and by `python -m src.create_admin`)."""

import re

# text@text.text without spaces. It only catches typos, it does not check that the address exists.
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
