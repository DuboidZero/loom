"""
Finds Git. Loom has to start without it: on Windows the window installs Git
while the backend is already running, and only cloning really needs it.
"""
import os
import shutil
import sys

# Importing GitPython fails without Git, unless it is told to stay quiet
os.environ.setdefault("GIT_PYTHON_REFRESH", "quiet")
import git  # noqa: E402


def _installed_git() -> str | None:
    """
    Path of the system's Git. A program that is already running does not learn
    about a new PATH, so on Windows this also looks where Git installs itself.
    """
    if found := shutil.which("git"):
        return found
    if sys.platform == "win32":
        for variable, folder in (("ProgramFiles", "Git"), ("ProgramFiles(x86)", "Git"),
                                 ("LocalAppData", "Programs\\Git")):
            path = os.path.join(os.environ.get(variable, ""), folder, "cmd", "git.exe")
            if os.path.isfile(path):
                return path
    return None


_found = False


def use_git(path: str) -> bool:
    """Uses the Git at `path` from now on. False, without a change, if it does not work."""
    global _found
    try:
        git.refresh(path)
    except (git.GitError, ImportError, OSError):
        return False
    _found = True
    return True


def ensure_git() -> bool:
    """Whether there is a Git to work with. Looks again as long as there is none."""
    if not _found and (path := _installed_git()):
        use_git(path)
    return _found
