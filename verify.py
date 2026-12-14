"""Run the pinned upstream checker and release the ephemeral anvil in the parent."""

import sys
import subprocess
import json
import time
import resource
from pathlib import Path
from ratchet import evm_miter as M, evm_gas
import z3

if __name__ == "__main__":
    f = Path(sys.argv[1])
    if len(sys.argv) == 2:
        with evm_gas.Anvil() as av:
            print(av.version, av.proc.pid, flush=True)
            subprocess.run(
                [
                    sys.executable,
                    "-X",
                    "faulthandler",
                    __file__,
                    str(f),
                    av.url,
                    av.version,
                ],
                timeout=155,
                check=True,
            )
    else:
        av = evm_gas.Anvil()
        av.url = sys.argv[2]
        av.version = sys.argv[3]
        z3.set_param("memory_max_size", 1850)
        start = time.monotonic()
        report = M.verify_bytes(f.read_bytes(), av)
        report["seconds"] = round(time.monotonic() - start, 3)
        report["max_rss_mib"] = round(
            resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            / (1048576 if sys.platform == "darwin" else 1024),
            1,
        )
        print(
            "local upstream",
            report["metric_value"],
            report["seconds"],
            report["max_rss_mib"],
            report["report"]["pairs"],
            flush=True,
        )
        f.with_suffix(".verified.json").write_text(json.dumps(report, indent=2) + "\n")
