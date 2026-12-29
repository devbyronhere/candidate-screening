"""The reply call's output contract (docs/decisions/reply-checks-and-allowed-facts.md, step 1)."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from screening.vocab import Language


class Reply(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(
        description=(
            "The WhatsApp message. Use placeholders exactly as given for lists and links, "
            "e.g. {stores}, {readback}, {upload_link}. Never type a URL."
        )
    )
    asks: list[str] = Field(description="Step ids this message asks for: exactly the given step.")
    language: Language
    acknowledges: list[str] = Field(description="Memory item ids the message mentions, e.g. m7.")
