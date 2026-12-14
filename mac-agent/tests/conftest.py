import os
import tempfile

# Keep tests away from the real ~/Library paths (set before focuslock_agent.config loads).
_tmp = tempfile.mkdtemp(prefix="focuslock-agent-tests-")
os.environ.setdefault("FOCUSLOCK_HOME", os.path.join(_tmp, "home"))
os.environ.setdefault("FOCUSLOCK_LOG_DIR", os.path.join(_tmp, "logs"))
