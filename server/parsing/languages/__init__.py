"""File extension -> language definition."""
from .base import LanguageSpec
from .c import C, CPP
from .csharp import CSHARP
from .dart import DART
from .go import GO
from .java import JAVA
from .javascript import JAVASCRIPT, TSX, TYPESCRIPT
from .kotlin import KOTLIN
from .php import PHP
from .ruby import RUBY
from .rust import RUST
from .shell import BASH, LUA
from .swift import SWIFT

LANGUAGES: dict[str, LanguageSpec] = {
    ".js": JAVASCRIPT, ".jsx": JAVASCRIPT,
    ".ts": TYPESCRIPT, ".tsx": TSX,
    ".java": JAVA,
    ".cs": CSHARP,
    ".c": C,
    ".cpp": CPP, ".hpp": CPP,
    ".h": CPP,  # may be either; the C++ grammar accepts nearly all C
    ".go": GO,
    ".rs": RUST,
    ".rb": RUBY,
    ".php": PHP,
    ".swift": SWIFT,
    ".kt": KOTLIN, ".kts": KOTLIN,
    ".dart": DART,
    ".lua": LUA,
    ".sh": BASH, ".bash": BASH,
}
