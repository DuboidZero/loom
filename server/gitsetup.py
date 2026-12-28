"""
Finds Git, and fetches one on Windows computers that have none.

Only cloning needs Git, so Loom starts and scans local folders without it. A
fetched Git is the newest MinGit, a small version for use by other programs. It
stays in Loom's own folder: nothing is installed, and nobody else sees it.
"""
import errno
import hashlib
import os
import platform
import re
import shutil
import sys
import tempfile
import time
import zipfile

import requests
from requests.adapters import HTTPAdapter
from urllib3.util import Retry

# Importing GitPython fails without Git, unless it is told to stay quiet
os.environ.setdefault("GIT_PYTHON_REFRESH", "quiet")
import git  # noqa: E402

OWN_GIT = os.path.join(os.path.expanduser("~"), ".loom", "git")  # one folder for each version
NEWEST = "https://api.github.com/repos/git-for-windows/git/releases/latest"
MAX_AGE = 60 * 24 * 60 * 60  # seconds after which the fetched Git is replaced, for its security fixes

_found = False


# What can go wrong, in words for the user. The exact error is only logged.
GIT_ERRORS = {
    "busy": "GitHub gets too many requests from your network right now. "
            "Try again in an hour, or install Git from git-scm.com.",
    "secure": "Git could not be downloaded, because the secure connection to GitHub was cut off. A virus scanner, "
              "a proxy or a very busy computer can cause this. Try again, or install Git from git-scm.com.",
    "proxy": "Git could not be downloaded, because the proxy of your network did not let Loom through. "
             "You can also install Git from git-scm.com.",
    "slow": "Git could not be downloaded, because GitHub did not answer in time. Please try again.",
    "offline": "Git could not be downloaded, because the connection to GitHub failed. Check your internet connection.",
    "github": "Git could not be downloaded, because GitHub answered with an error. Please try again later.",
    "checksum": "The newest Git has no checksum, so Loom did not use it.",
    "computer": "There is no Git download for this computer.",
    "damaged": "The Git download was damaged. Please try again.",
    "full": "Git could not be unpacked, because the disk is full.",
    "denied": "Git could not be unpacked, because Loom was not allowed to write its files. "
              "A virus scanner can cause this. Try again, or install Git from git-scm.com.",
    "unpack": "Git could not be unpacked. Please try again, or install Git from git-scm.com.",
    "broken": "Git was downloaded, but does not run on this computer.",
}


class GitDownloadError(Exception):
    """Git could not be fetched. The reason is one of GIT_ERRORS."""

    def __init__(self, reason: str):
        super().__init__(GIT_ERRORS[reason])
        self.reason = reason


def _reason(e: Exception) -> str:
    """Which of GIT_ERRORS a failed download or a failure to unpack is."""
    for kind, reason in ((requests.exceptions.SSLError, "secure"), (requests.exceptions.ProxyError, "proxy"),
                         (requests.Timeout, "slow"), (requests.ConnectionError, "offline"),
                         (requests.exceptions.ChunkedEncodingError, "offline"), (requests.RequestException, "github"),
                         (PermissionError, "denied")):
        if isinstance(e, kind):
            return reason
    return "full" if getattr(e, "errno", None) == errno.ENOSPC else "unpack"


def _own_git() -> str | None:
    """Path of the Git that Loom fetched, if it did."""
    versions = os.listdir(OWN_GIT) if os.path.isdir(OWN_GIT) else []
    paths = [os.path.join(OWN_GIT, v, "cmd", "git.exe") for v in versions]
    return max((p for p in paths if os.path.isfile(p)), key=os.path.getmtime, default=None)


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
    if not _found and (path := _installed_git() or _own_git()):
        use_git(path)
    return _found


def needs_download() -> bool:
    """Whether fetch_git() has something to do: there is no Git, or only an old one of ours."""
    if sys.platform != "win32":
        return False
    if not ensure_git():
        return True
    own = _own_git()
    in_use = git.Git.GIT_PYTHON_GIT_EXECUTABLE
    return own is not None and in_use == own and time.time() - os.path.getmtime(own) > MAX_AGE


def _connection() -> requests.Session:
    """Tries again when a connection fails, as it does on a bad network or a very busy computer."""
    session = requests.Session()
    session.mount("https://", HTTPAdapter(max_retries=Retry(total=3, backoff_factor=1, respect_retry_after_header=False)))
    return session


def _newest_mingit(connection: requests.Session) -> tuple:
    """(file name, address, SHA-256) of the newest MinGit for this processor."""
    kind = "arm64" if platform.machine().upper() == "ARM64" else "64-bit"
    release = connection.get(NEWEST, timeout=20)
    if release.status_code in (403, 429):  # 60 requests per hour, shared by everyone behind one address
        raise GitDownloadError("busy")
    release.raise_for_status()
    for asset in release.json()["assets"]:
        if re.fullmatch(rf"MinGit-[\d.]+-{kind}\.zip", asset["name"]):
            algorithm, _, digest = (asset.get("digest") or "").partition(":")
            if algorithm != "sha256" or not digest:
                raise GitDownloadError("checksum")
            return asset["name"], asset["browser_download_url"], digest
    raise GitDownloadError("computer")


def _move(source: str, target: str) -> None:
    """Moves a new folder into place. Virus scanners may hold on to its files at first."""
    for attempt in range(20):
        try:
            os.replace(source, target)
            return
        except PermissionError:
            if attempt == 19:
                raise
            time.sleep(0.5)


def fetch_git():
    """
    Fetches the newest MinGit and uses it from now on. Yields the progress in
    percent. Raises GitDownloadError; a Git that was there before keeps working.
    """
    try:
        connection = _connection()
        name, address, digest = _newest_mingit(connection)
        os.makedirs(OWN_GIT, exist_ok=True)
        target = os.path.join(OWN_GIT, name.removesuffix(".zip"))
        # In the same folder, so that the finished one can be moved into place
        with tempfile.TemporaryDirectory(
                dir=OWN_GIT, prefix="tmp-", ignore_cleanup_errors=True) as work:
            archive = os.path.join(work, name)
            checksum, received = hashlib.sha256(), 0
            with connection.get(address, stream=True, timeout=30) as download, open(archive, "wb") as file:
                download.raise_for_status()
                total = int(download.headers.get("content-length") or 0)
                for chunk in download.iter_content(1 << 20):
                    file.write(chunk)
                    checksum.update(chunk)
                    received += len(chunk)
                    if total:
                        yield min(99, received * 100 // total)
            if checksum.hexdigest() != digest:
                raise GitDownloadError("damaged")
            unpacked = os.path.join(work, "git")
            with zipfile.ZipFile(archive) as files:
                files.extractall(unpacked)
            shutil.rmtree(target, ignore_errors=True)
            _move(unpacked, target)
        path = os.path.join(target, "cmd", "git.exe")
        os.utime(path)  # its age counts from now, see MAX_AGE
        if not use_git(path):
            raise GitDownloadError("broken")
    except (OSError, zipfile.BadZipFile) as e:  # which includes everything from requests
        raise GitDownloadError(_reason(e)) from e
    for version in os.listdir(OWN_GIT):
        if os.path.join(OWN_GIT, version) != target:
            shutil.rmtree(os.path.join(OWN_GIT, version), ignore_errors=True)
    yield 100
