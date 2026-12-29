"""The error of a failed PSID check."""


class PsidCheckError(Exception):
    """Names the file, the check and the variable, never a value or a count (D-134)."""

    def __init__(self, file: str, check: str, variable: str | None = None) -> None:
        super().__init__(file, check, variable)
        self.file = file
        self.check = check
        self.variable = variable

    def __str__(self) -> str:
        parts = [self.file, self.check, self.variable, "fail"]
        return " ".join(part for part in parts if part is not None)
