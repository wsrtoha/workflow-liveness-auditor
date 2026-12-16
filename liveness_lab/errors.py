"""Refusal codes and the single error object the laboratory prints.

A refusal is not a finding. A finding describes something wrong in the data
that the laboratory understood. A refusal means the laboratory would not
evaluate at all. The two never mix, and a refusal prints no partial report.
"""


class Refusal(Exception):
    """Raised when input or configuration cannot be evaluated.

    The message is a fixed phrase chosen from this module. It never carries a
    path, a host name, a user value or anything else read from the input,
    because the report must not leak what it was pointed at.
    """

    def __init__(self, code: str, detail: str) -> None:
        super().__init__(detail)
        self.code = code
        self.detail = detail


# Input shape and encoding.
INPUT_SCHEMA = "INPUT_SCHEMA"
INPUT_UNKNOWN_KEY = "INPUT_UNKNOWN_KEY"
INPUT_DUPLICATE_KEY = "INPUT_DUPLICATE_KEY"
INPUT_TYPE = "INPUT_TYPE"
INPUT_TIME_FORMAT = "INPUT_TIME_FORMAT"
INPUT_ID_FORMAT = "INPUT_ID_FORMAT"
INPUT_DEPTH = "INPUT_DEPTH"
INPUT_ENCODING = "INPUT_ENCODING"
INPUT_PATH = "INPUT_PATH"
INPUT_LIMIT = "INPUT_LIMIT"

# Schedule configuration.
CONFIG_WINDOW_OVERLAP = "CONFIG_WINDOW_OVERLAP"
CONFIG_WINDOW_BOUNDS = "CONFIG_WINDOW_BOUNDS"
CONFIG_LATENCY_BOUNDS = "CONFIG_LATENCY_BOUNDS"
CONFIG_COVERAGE = "CONFIG_COVERAGE"

# Output size.
OUTPUT_LIMIT = "OUTPUT_LIMIT"

ALL_CODES = (
    INPUT_SCHEMA, INPUT_UNKNOWN_KEY, INPUT_DUPLICATE_KEY, INPUT_TYPE,
    INPUT_TIME_FORMAT, INPUT_ID_FORMAT, INPUT_DEPTH, INPUT_ENCODING,
    INPUT_PATH, INPUT_LIMIT, CONFIG_WINDOW_OVERLAP, CONFIG_WINDOW_BOUNDS,
    CONFIG_LATENCY_BOUNDS, CONFIG_COVERAGE, OUTPUT_LIMIT,
)


def error_object(refusal: Refusal) -> dict:
    """Return the one small object printed when the laboratory refuses."""
    return {"error": {"code": refusal.code, "detail": refusal.detail}}
