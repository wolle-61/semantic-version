import re

ENCODING = "utf-8"
LEADING_DIGITS_RE = re.compile(r"^(\d+)(.*)$")
DIGIT_GROUP_RE = re.compile(r"^\.(\d+)(.*)$")
DEFAULT_NAMESPACE = "v"
VALID_NAMESPACE_RE = re.compile(r"^[0-9a-z_.+~-]*[a-z_.+~-]$", re.IGNORECASE)
