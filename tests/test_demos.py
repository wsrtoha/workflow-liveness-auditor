"""The committed demonstration results must still be what the code produces.

The runner writes into a fresh temporary directory, and both files are then
compared byte for byte with the copies committed under demo/results. A change
in behavior that alters any outcome, or any wording of the summary, fails here
before it can reach a reader as a stale document.
"""

import os
import subprocess
import sys
import tempfile
import unittest

from support import REPO_ROOT


class Demonstrations(unittest.TestCase):

    def test_regenerated_results_match_the_committed_copies(self):
        with tempfile.TemporaryDirectory() as outdir:
            finished = subprocess.run(
                [sys.executable, os.path.join(REPO_ROOT, "demo", "run_demos.py"), outdir],
                capture_output=True, text=True, cwd=REPO_ROOT,
            )
            self.assertEqual(finished.returncode, 0, finished.stderr)
            for name in ("results.json", "summary.md"):
                with open(os.path.join(outdir, name), "rb") as produced, \
                        open(os.path.join(REPO_ROOT, "demo", "results", name), "rb") as committed:
                    self.assertEqual(produced.read(), committed.read(), name)


if __name__ == "__main__":
    unittest.main()
