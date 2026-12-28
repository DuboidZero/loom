"""
Finds out which files of a folder Git ignores, by asking Git itself. That
covers every rule: patterns, paths, exceptions, and .gitignore files in
subfolders.
"""
import os
import tempfile

from gitsetup import ensure_git, git


def _git(folder: str, *args) -> tuple:
    """Runs Git in a folder. Returns (exit code, output)."""
    code, output, _ = git.Git(folder).execute(
        # A repository may name a program for `fsmonitor`, which Git would run
        [git.Git.GIT_PYTHON_GIT_EXECUTABLE or "git", "-c", "core.fsmonitor=false", *args],
        with_extended_output=True, with_exceptions=False,
        stdout_as_string=False, strip_newline_in_stdout=False)
    return code, output


def _inside_repository(folder: str) -> bool:
    """
    True if a repository decides what counts in this folder. False for a folder
    that its repository ignores: whoever opens that wants to see what is in it.
    """
    code, prefix = _git(folder, "rev-parse", "--show-prefix")
    if code != 0:
        return False
    return not prefix.strip() or _git(folder, "check-ignore", "-q", folder)[0] == 1


def kept_files(folder: str) -> set | None:
    """
    Full paths of all files that Git does not ignore, also in repositories
    inside this one. None if Git cannot tell, or is not there.
    """
    if not ensure_git():
        return None
    kept = set()
    with tempfile.TemporaryDirectory() as empty:
        # Lets Git apply the rules to a folder that is not a repository
        outside = ["--git-dir", os.path.join(empty, ".git"), "--work-tree"]

        def visit(folder):
            options = ["ls-files", "-z", "--others", "--exclude-standard"]
            code = 1
            if _inside_repository(folder):
                code, output = _git(folder, *options, "--cached")
            if code != 0:
                if not os.path.isdir(outside[1]) and _git(empty, "init", "-q", "--template=")[0] != 0:
                    return False
                code, output = _git(folder, *outside, folder, *options)
            if code != 0:
                return False
            for name in output.split(b"\0"):
                if not name:
                    continue
                path = os.path.normpath(os.path.join(folder, os.fsdecode(name)))
                if os.path.isdir(path) and not os.path.islink(path):
                    # Git names other repositories, but does not look inside
                    if not visit(path):
                        return False
                else:
                    kept.add(path)
            return True

        try:
            return kept if visit(folder) else None
        except (OSError, git.GitError):
            return None
