from pydantic import BaseModel


class TriggerIssue(BaseModel):
    """A node-side failure, distinct from an empty successful response."""

    status: int
    code: str
    message: str
    candidates: list[str] | None = None
