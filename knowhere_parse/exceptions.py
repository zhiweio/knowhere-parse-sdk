"""Exception hierarchy for the Knowhere Parse SDK."""


class KnowhereParseError(Exception):
    """Base exception for all Knowhere Parse SDK errors."""


class ConfigError(KnowhereParseError):
    """Raised when SDK configuration is missing or invalid."""


class ParseError(KnowhereParseError):
    """Raised when document parsing fails."""


class OutputError(KnowhereParseError):
    """Raised when writing or packaging SDK output fails."""


class ValidationError(KnowhereParseError):
    """Raised when a value fails validation (e.g. path escapes directory)."""


class ChecksumError(KnowhereParseError):
    """Raised when ZIP checksum verification fails."""
