from dataclasses import dataclass, field
import re
import unicodedata


def normalize(text: str) -> str:
    """Lowercase, strip accents and bracketed suffixes ("(Remastered 2011)", "- Live")."""
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    text = text.lower()
    text = re.sub(r"\(.*?\)|\[.*?\]", "", text)
    text = re.sub(r"\s-\s.*$", "", text)
    text = re.sub(r"[^a-z0-9 ]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


@dataclass
class Track:
    id: int  # Deezer track id
    title: str
    artist: str
    artist_id: int
    preview: str = ""
    link: str = ""
    isrc: str = ""

    @property
    def key(self) -> str:
        """Identity used for de-duplication across versions/remasters."""
        return f"{normalize(self.artist)}::{normalize(self.title)}"

    def label(self) -> str:
        return f"{self.artist} - {self.title}"


@dataclass
class Candidate:
    track: Track
    collab: float = 0.0
    sources: set = field(default_factory=set)
    vibe: float | None = None
    taste: float = 0.0
    score: float = 0.0
