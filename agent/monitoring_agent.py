#!/usr/bin/env python3
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

source = Path(__file__).resolve().parents[1] / "backend" / "app" / "monitoring_agent.py"
spec = importlib.util.spec_from_file_location("rootlens_monitoring_agent", source)
if spec is None or spec.loader is None:
    raise RuntimeError("RootLens monitoring agent source was not found")
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)

if __name__ == "__main__":
    module.main()
