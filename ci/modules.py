"""Fetch one commit per submodule. Avoid cloning HEAD and then fetching the pin serially."""
import concurrent.futures
import configparser
import subprocess
from pathlib import Path


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def fetch(section):
    path = config[section]["path"]
    url = git("config", "--get", section.replace(' "', ".").rstrip('"') + ".url")
    sha = git("rev-parse", "HEAD:" + path)
    print(path, sha, flush=True)
    git("init", "--quiet", path)
    git("-C", path, "remote", "add", "origin", url)
    for attempt in range(3):
        try:
            git("-C", path, "fetch", "--quiet", "--depth=1", "--no-tags", "origin", sha)
            break
        except subprocess.CalledProcessError:
            if attempt == 2:
                raise
    git("-C", path, "checkout", "--quiet", "--detach", sha)
    if (Path(path) / ".gitmodules").exists():
        git("-C", path, "submodule", "update", "--init", "--depth=1", "--recursive", "--jobs=4")


config = configparser.ConfigParser(interpolation=None)
config.read(".gitmodules")
git("submodule", "init")
with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
    list(pool.map(fetch, config.sections()))
