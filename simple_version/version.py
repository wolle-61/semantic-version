"""The simple version class.

The simple version should consist of a fixed namespace prefix,
followed by the version string itself.
The version string may consist of one or more digit groups separated by '.'
characters, i.e. '2.0.1.1'.

The `namespace` must not be empty and should not end with a digit.
The version string may be followed by any verbatim text which should be
of the character set alphanumeric or any special characters "_.+-~".

Note: assume a minimum python version of 3.9
"""

from .constants import (
    DEFAULT_NAMESPACE,
    DIGIT_GROUP_RE,
    LEADING_DIGITS_RE,
    VALID_NAMESPACE_RE,
)
from .exceptions import VersionError, VersionParameterError


class SimpleVersion:
    def __init__(
        self,
        version: str = "",
        namespace: str = DEFAULT_NAMESPACE,
        max_value: int = 0,
        min_fields: int = 1,
        max_fields: int = 3,
    ):
        """Create a semantic version instance.

        :param version: The version string.
        :param namespace: The namespace prefix for all versions
        :param max_value: The max field value (0: unlimited)
        :param min_fields: The min number of fields
        :param max_fields: The max number of fields (0: unlimited)
        :raise VersionParameterError: If :namespace: is not a str
            or does not mtahc the RE `VALID_NAMESPACE_RE`.
        """
        if not namespace:
            namespace = ""
        elif not isinstance(namespace, str) or not VALID_NAMESPACE_RE.match(namespace):
            raise VersionParameterError(
                f'namespace="{str(namespace)}" must match "{str(VALID_NAMESPACE_RE)}"'
            )
        if not isinstance(max_value, int) or max_value < 0:
            raise VersionParameterError(
                f"max_value={str(max_value)} must be a positive int"
            )
        if not isinstance(min_fields, int) or min_fields < 1:
            raise VersionParameterError(
                f"min_fields={str(min_fields)} must be an int >= 1"
            )
        if not isinstance(max_fields, int) or max_fields < 0:
            raise VersionParameterError(
                f"max_fields={str(max_fields)} mut be a positive int"
            )
        self.namespace = namespace
        self.max_value = int(max_value)
        self.min_fields = int(min_fields) if min_fields and int(min_fields) > 0 else 1
        self.max_fields = int(max_fields)
        if self.max_fields and self.min_fields > self.max_fields:
            raise VersionParameterError(
                f"min_fields={min_fields:d} must be <= max_fields={max_fields:d}"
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
        version = version.removeprefix(self.namespace)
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
        value = self.fields[field] + 1
        if self.max_value > 0 and value > self.max_value:
            raise VersionError(
                f"cannot increment field {field:d} above max value {self.max_value:d}"
            )
        self.fields[field] = value
        field += 1
        while field < len(self.fields):
            self.fields[field] = 0
            field += 1

    def validate(self):
        """Validate the current version.

        A version is considered valid if:
        - there is at least one field.
        - each field's value is 0 <= value <= max_value

        :raise VersionError: If the validation failed.
        """
        if not self.fields:
            raise VersionError("empty version")
        for index, value in enumerate(self.fields):
            if (
                not isinstance(value, int)
                or value < 0
                or (self.max_value > 0 and value > self.max_value)
            ):
                raise VersionError(
                    f"version[{index}]={value:d} is out of range(0, {self.max_value:d})"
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
