"""Render every built-in template into a temp folder and run `docker compose config` on it."""

import subprocess
import sys
import tempfile
from pathlib import Path

from spinup import projects, render
from spinup.catalog import load_catalog


def main() -> int:
    failed = 0
    with tempfile.TemporaryDirectory() as home:
        import os

        os.environ["SPINUP_HOME"] = home
        for tpl in load_catalog().all():
            req = render.InstallRequest(template=tpl.id, project=tpl.id, version=tpl.versions[0],
                                        accept_permissions=True)
            v = render.validate_request(tpl, req, check_ports=False)
            if not v.ok:
                print(f"✖ {tpl.id}: defaults don't validate: {v.errors}")
                failed += 1
                continue
            d: Path = projects.write(tpl, tpl.id, v.values, expose=False)
            res = subprocess.run(["docker", "compose", "config", "--quiet"], cwd=d,
                                 capture_output=True, text=True)
            if res.returncode:
                print(f"✖ {tpl.id}: {res.stderr.strip()}")
                failed += 1
            else:
                print(f"✔ {tpl.id}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
