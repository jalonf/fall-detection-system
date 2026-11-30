"""E-mail address rule, shared by the sign-in and sign-up forms and `python -m src.create_admin`."""

import re

# Text, "@", text, ".", text, without spaces: it catches typos; whether the address exists is not checked.
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
