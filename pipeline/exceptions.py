class InvalidReadingError(Exception):
    """Raised when a water reading cannot be accepted."""


class CsvFileError(Exception):
    """Raised when a CSV file cannot be used."""