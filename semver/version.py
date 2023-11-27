import re
from typing import Optional

LEADING_DIGITS_RE = re.compile(r'^(\d+)(.*)$')
DIGIT_GROUP_RE = re.compile(r'^\.(\d+)(.*)$')
DEFAULT_NAMESPACE = 'v'
VALID_REVISION_RE = re.compile(r'^[0-9a-z_.+~]+$', re.I)
VALID_NAMESPACE_RE = re.compile(r'^[0-9a-z_.+-]*[a-z_.+-]$', re.I)


class VersionError(RuntimeError):

    pass


class VersionParameterError(VersionError):

    pass


class VersionInvalidError(VersionError):

    pass


class SemanticVersion:

    def __init__(self, namespace: Optional[str] = None,
                 revision: Optional[str] = None,
                 max_value: int = 10000, min_fields: int = 1,
                 max_fields: int = 4):
        """Create a semantic version instance.

        :param namespace: The optional namespace for all versions
        :param revision: The optional revision
        :param max_value: The max field value (0: unlimited)
        :param min_fields: The min number of fields
        :param max_fields: The max number of fields (0: unlimited)
        :raise VersionParameterError: If :namespace: is not a str or ends with digit
        """
        if not namespace:
            namespace = DEFAULT_NAMESPACE
        elif (not isinstance(namespace, str)
              or not VALID_NAMESPACE_RE.match(namespace)):
            raise VersionParameterError(
                f'namespace="{str(namespace)}" must match "{str(VALID_NAMESPACE_RE)}"')
        if revision and (not isinstance(revision, str)
                         or not VALID_REVISION_RE.match(revision)):
            raise VersionParameterError(
                f'revision="{str(revision)}" is not "{str(VALID_REVISION_RE)}"')
        self.revision = revision.lower() if revision else None
        self.namespace = namespace
        self.text_after_version = None
        self.max_value = int(max_value)
        self.min_fields = int(min_fields) if min_fields else 1
        self.max_fields = int(max_fields)
        if self.min_fields > self.max_fields:
            raise VersionParameterError(
                f'min_fields={str(min_fields)} must be <= {str(max_fields)}')
        self.fields = [0] * self.min_fields

    def __str__(self) -> str:
        """Get the str representation of the current version.

        :return: The current version as str.
        """
        return '.'.join([str(num) for num in self.fields])

    def __lt__(self, other: object) -> bool:
        return self.fields < other.fields

    def get_escaped_version(self) -> str:
        """Get the version as str, including the namespace namespace.

        :return: The current version prefixed by the :namespace:.
        """
        return f'{self.namespace}{str(self)}'

    def parse(self, version: str):
        """Parse a version string.

        :param version: The version string to parse
        :raise VersionParameterError: If the version string cannot be parsed
        """
        if version.startswith(self.namespace):
            version = version[len(self.namespace):]
        last_match = LEADING_DIGITS_RE.match(version)
        if not last_match:
            raise VersionParameterError(f'Invalid version string: "{version}"')
        self.fields = []
        while last_match:
            self.fields += [int(last_match.group(1))]
            text = last_match.group(2)
            last_match = DIGIT_GROUP_RE.match(text)
        if self.max_fields and len(self.fields) > self.max_fields:
            raise VersionParameterError(
                f'Version "{version}": too many fields, max={self.max_fields}')
        if len(self.fields) < self.min_fields:
            self.fields += [0] * (self.min_fields - len(self.fields))
        self.text_after_version = text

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
            raise VersionParameterError('field index out of range')
        self.fields[field] += 1
        field += 1
        while field < len(self.fields):
            self.fields[field] = 0
            field += 1

    def validate(self):
        """Validate the current version.

        A version is considered valid if:
        - there is at least one field.

        :raise VersionInvalidError: If the validation failed.
        """
        if not self.fields:
            raise VersionInvalidError('empty version')
        for index, value in enumerate(self.fields):
            if (not isinstance(value, int) or value < 0
                    or (self.max_value and value > self.max_value)):
                raise VersionInvalidError(
                    f'version[{index}]={str(value)} is out of range')

    def load(self):
        """Load the version from permanent storage.

        This function has to be implemented by a child class.
        I.e. for git this may read the closest version tag.
        """
        raise NotImplementedError()

    def save(self):
        """Save the version to permanent storage.

        This function has to be implemented by a child class.
        I.e. for git this may create a new version tag.
        """
        raise NotImplementedError()
