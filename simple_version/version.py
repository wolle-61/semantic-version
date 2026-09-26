"""The simple version class.

The simple version should consist of a fixed namespace prefix,
followed by the version string itself.
The version string may consist of one or more digit groups separated by '.'
characters, i.e. '2.0.1.1'.
The `namespace` must not be empty and should not end with a digit.
The version string may be followed by any verbatim text which should be
of the character set alphanumeric or any special characters "_.+-~".
"""

import re

LEADING_DIGITS_RE = re.compile(r"^(\d+)(.*)$")
DIGIT_GROUP_RE = re.compile(r"^\.(\d+)(.*)$")
DEFAULT_NAMESPACE = "v"
VALID_NAMESPACE_RE = re.compile(r"^[0-9a-z_.+~-]*[a-z_.+~-]$", re.I)


def maybe_version(text: str, namespace: str = DEFAULT_NAMESPACE) -> bool:
    """Test if the text may be a version str.

    :param text: The input text.
    :param namespace: The namespace prefix.
    :return: Flag indicating a possible version str.
        i.e. The :text: has a matching namespace prefix, followed by digits.
    """
    text = str(text)
    namespace = str(namespace) if namespace else DEFAULT_NAMESPACE
    return text.startswith(namespace) and bool(
        LEADING_DIGITS_RE.match(text[len(namespace) :])
    )


class VersionError(RuntimeError):
    pass


class VersionParameterError(VersionError):
    pass


class VersionInvalidError(VersionError):
    pass


class SimpleVersion:
    def __init__(
        self,
        version: str = '',
        namespace: str = DEFAULT_NAMESPACE,
        max_value: int = 0,
        min_fields: int = 1,
        max_fields: int = 0,
    ):
        """Create a semantic version instance.

        :param version: The version string.
        :param namespace: The namespace prefix for all versions
        :param max_value: The max field value (0: unlimited)
        :param min_fields: The min number of fields
        :param max_fields: The max number of fields (0: unlimited)
        :raise VersionParameterError: If :namespace: is not a str
            or ends with a digit character
        """
        if not namespace:
            namespace = ""
        elif not isinstance(namespace, str) or not VALID_NAMESPACE_RE.match(namespace):
            raise VersionParameterError(
                f'namespace="{str(namespace)}" must match "{str(VALID_NAMESPACE_RE)}"'
            )
        self.namespace = namespace
        self.max_value = int(max_value)
        self.min_fields = int(min_fields) if min_fields else 1
        self.max_fields = int(max_fields)
        if self.max_fields and self.min_fields > self.max_fields:
            raise VersionParameterError(
                f"min_fields={str(min_fields)} must be <= {str(max_fields)}"
            )
        self.fields = [0] * self.min_fields
        self.extra = ""
        if version:
            self.parse(version)

    def clear(self):
        self.fields = [0] * self.min_fields
        self.extra = ""

    def __str__(self) -> str:
        """Get the str representation of the current version.

        :return: The current version as str.
        """
        return ".".join([str(num) for num in self.fields])

    def to_simple_version(self, version):
        """Convert a semantic version string to a simplified version.

        The version object will inherit all parameters from the current version object.
        If `version` is a SimpleVersion object it will be returned as-is.

        :param version: The semantic version string to convert
        :return: The version as SimpleVersion object.
        :raise VersionParameterError: If the parameter `version` is neither a SimpleVersion object nor a string.
        :raise VersionParameterError: If the parameter `version` string cannot be parsed into a SimpleVersion object.
        """
        if isinstance(version, str):
            return SimpleVersion(
                version,
                namespace=self.namespace,
                max_value=self.max_value,
                min_fields=self.min_fields,
                max_fields=self.max_fields,
            )
        if isinstance(version, SimpleVersion):
            return version
        raise VersionParameterError("Parameter must be `SimpleVersion` or `str`")

    def __lt__(self, other) -> bool:
        return self.fields < self.to_simple_version(other).fields

    def __gt__(self, other) -> bool:
        return self.fields > self.to_simple_version(other).fields

    def __eq__(self, other) -> bool:
        return self.fields == self.to_simple_version(other).fields

    def get_escaped_version(self) -> str:
        """Get the version as str, including the namespace.

        :return: The current version prefixed by the :namespace:.
        """
        return f"{self.namespace}{str(self)}"

    def parse(self, version: str) -> None:
        """Parse a version string.

        :param version: The version string to parse, a leading `namespace` is optional.
        :raise VersionParameterError: If the version string cannot be parsed
        """
        # strip any `namespace` prefix if present
        if version.startswith(self.namespace):
            version = version[len(self.namespace) :]
        last_match = LEADING_DIGITS_RE.match(version)
        if not last_match:
            raise VersionParameterError(f'Invalid version string: "{version}"')
        self.fields = []
        text = ""
        while last_match:
            self.fields += [int(last_match.group(1))]
            text = last_match.group(2)
            last_match = DIGIT_GROUP_RE.match(text)
        if self.max_fields and len(self.fields) > self.max_fields:
            raise VersionParameterError(
                f'Version "{version}": too many fields, max={self.max_fields}'
            )
        if len(self.fields) < self.min_fields:
            self.fields += [0] * (self.min_fields - len(self.fields))
        self.extra = text

    def increment(self, field: int = -1):
        """Increment the version number.

        :param field: The version field to start incrementing.
            All lower fields are reset to 0.
            (default: -1, i.e. the last field)
        """
        field = int(field)
        if field < 0:
            field += len(self.fields)
        if field < 0 or field >= len(self.fields):
            raise VersionParameterError("field index out of range")
        self.fields[field] += 1
        field += 1
        while field < len(self.fields):
            self.fields[field] = 0
            field += 1

    def validate(self):
        """Validate the current version.

        A version is considered valid if:
        - there is at least one field.
        - each field's value is 0 <= value <= max_value

        :raise VersionInvalidError: If the validation failed.
        """
        if not self.fields:
            raise VersionInvalidError("empty version")
        for index, value in enumerate(self.fields):
            if (
                not isinstance(value, int)
                or value < 0
                or (self.max_value and value > self.max_value)
            ):
                raise VersionInvalidError(
                    f"version[{index}]={str(value)} is out of range"
                )

    def load(self):
        """Load the version from permanent storage.

        This function has to be implemented by a child class.
        I.e. for git this may read the nearest version tag.
        """
        raise NotImplementedError()

    def save(self):
        """Save the version to permanent storage.

        This function has to be implemented by a child class.
        I.e. for git this may create a new version tag.
        """
        raise NotImplementedError()
