"""The real custody service for a composed journey: its jar and a Java runtime, or a skip that names what is missing.

* the jar: ``SPEC_KITTY_CUSTODY_JAR``, else the newest under ``~/.local/share/custody-service/``
  (where ``execution-service/tools/install-local.sh`` puts it);
* Java: ``SPEC_KITTY_CUSTODY_JAVA``, else ``java`` on ``PATH``.

A test that uses these carries ``pytest.mark.custody_jar``.
"""

from __future__ import annotations

import os
import pwd
import re
import shutil
import subprocess
from pathlib import Path

import pytest

__all__ = ["custody_jar", "custody_java"]


def custody_jar() -> Path:
    named = os.environ.get("SPEC_KITTY_CUSTODY_JAR")
    if named:
        return Path(named)
    # The account's own home: the test session's HOME is an isolated directory.
    installed = Path(pwd.getpwuid(os.getuid()).pw_dir) / ".local" / "share" / "custody-service"
    jars = sorted(installed.glob("*/undertaking-custody-api-*.jar"), key=lambda jar: jar.stat().st_mtime)
    if not jars:
        pytest.skip(f"no custody service jar: set SPEC_KITTY_CUSTODY_JAR, or install one under {installed} (execution-service/tools/install-local.sh)")
    return jars[-1]


def custody_java() -> str:
    java = os.environ.get("SPEC_KITTY_CUSTODY_JAVA") or shutil.which("java")
    if not java:
        pytest.skip("no Java runtime: set SPEC_KITTY_CUSTODY_JAVA to a Java 25 (or later) `java`")
    said = subprocess.run([java, "-version"], capture_output=True, text=True, check=False).stderr
    major = re.search(r'version "(\d+)', said)
    if major is None or int(major.group(1)) < 25:
        pytest.skip(f"the custody service needs Java 25 or later; {java} is not (set SPEC_KITTY_CUSTODY_JAVA)")
    return java
