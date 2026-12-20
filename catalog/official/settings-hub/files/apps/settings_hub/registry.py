"""Daftar bagian pengaturan. Aplikasi lain mendaftarkan bagiannya sendiri lewat ``register_section``."""
from dataclasses import dataclass

_SECTIONS: dict[str, "Section"] = {}


@dataclass(frozen=True)
class Section:
    key: str
    title: str
    url_name: str
    description: str = ""
    order: int = 100


def register_section(key: str, title: str, url_name: str, description: str = "", order: int = 100) -> Section:
    section = Section(key, title, url_name, description, order)
    _SECTIONS[key] = section
    return section


def sections() -> list[Section]:
    return sorted(_SECTIONS.values(), key=lambda s: (s.order, s.title))
