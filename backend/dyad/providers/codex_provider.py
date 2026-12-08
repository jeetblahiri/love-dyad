"""Run one isolated Codex CLI turn using the user's saved ChatGPT login."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from dyad.config import LLMSection
from dyad.providers.base import FatalError, LLMRequest, ProviderResponse, RateLimited, TransientError, UsageLimitReached
from dyad.settings import get_settings


_MAC_CLI = "/Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex"


class CodexProvider:
    name = "codex"

    def __init__(self):
        self.binary = (get_settings().codex_bin or os.getenv("CODEX_APP_RUNTIME_CLI_PATH")
                       or (_MAC_CLI if os.access(_MAC_CLI, os.X_OK) else shutil.which("codex")))
        if not self.binary:
            raise FatalError("Install Codex CLI or set DYAD_CODEX_BIN to its executable.")
        # Keep CLI auth in its normal credential store. No provider keys, endpoint overrides,
        # parent chat IDs or desktop connector sockets are inherited by the simulated agents.
        self.env = {k: os.environ[k] for k in (
            "HOME", "PATH", "CODEX_HOME", "TMPDIR", "USER", "LOGNAME", "LANG", "LC_ALL", "SystemRoot",
            "USERPROFILE", "LOCALAPPDATA", "APPDATA", "HTTPS_PROXY", "HTTP_PROXY", "NO_PROXY",
            "SSL_CERT_FILE", "SSL_CERT_DIR") if k in os.environ}
        try:
            status = subprocess.run([self.binary, "login", "status"], env=self.env,
                                    capture_output=True, text=True, timeout=15)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise FatalError(f"Could not check Codex login: {exc}") from exc
        if status.returncode or "logged in using chatgpt" not in (status.stdout + status.stderr).lower():
            raise FatalError("Sign in to Codex with ChatGPT using 'codex login'.")
        # A stable empty working directory across this provider's turns avoids changing
        # the model-visible workspace path on every call. Each CLI session stays ephemeral.
        self.workspace = TemporaryDirectory(prefix="dyad-codex-work-")

    def generate(self, req: LLMRequest, schema: dict, settings: LLMSection) -> ProviderResponse:
        with TemporaryDirectory(prefix="dyad-codex-") as directory:
            root = Path(directory).resolve()
            instructions = root / "instructions.txt"
            instructions.write_text(req.system + "\nUse only the supplied context. Answer directly without tools.",
                                    encoding="utf-8")
            (root / "schema.json").write_text(json.dumps(schema), encoding="utf-8")
            args = [self.binary, "exec", "--ignore-user-config", "--ephemeral", "--skip-git-repo-check",
                    "--sandbox", "read-only", "--model", settings.model, "--json", "--output-schema", str(root / "schema.json"),
                    "-c", "forced_login_method=chatgpt", "-c", "model_provider=openai", "-c", "web_search=disabled",
                    "-c", "project_doc_max_bytes=0", "-c", f"model_instructions_file={json.dumps(str(instructions))}"]
            for feature in ("shell_tool", "apps", "plugins", "hooks", "memories", "multi_agent", "view_image"):
                args.extend(["--disable", feature])
            args.extend(["--enable", "skip_host_skill_discovery", "--enable", "omit_skill_descriptions",
                         "--disable", "unified_exec", "--disable", "multi_agent_v2"])
            if settings.effort:
                args.extend(["-c", f"model_reasoning_effort={settings.effort}"])
            try:
                result = subprocess.run([*args, "-"], input=req.user, cwd=self.workspace.name, env=self.env,
                                        capture_output=True, text=True, timeout=settings.timeout_s)
            except subprocess.TimeoutExpired as exc:
                raise TransientError(f"Codex exceeded its {settings.timeout_s:g}s timeout") from exc
            except OSError as exc:
                raise FatalError(f"Could not start Codex: {exc}") from exc

        final = None
        usage = None
        model_served = None
        reported_model = None
        event_types = set()
        error = None
        diagnostic = ""
        used_tool = False
        for line in result.stdout.splitlines():
            try:
                event = json.loads(line)
            except ValueError as exc:
                raise FatalError("Codex returned an invalid JSON event") from exc
            kind = event.get("type")
            event_types.add(str(kind))
            if kind in ("header", "session.configured", "session.created", "thread.started", "turn.started", "turn.completed"):
                for meta in (event, event.get("session"), event.get("config"), event.get("header")):
                    if isinstance(meta, dict):
                        if isinstance(meta.get("model_served"), str):
                            model_served = meta["model_served"]
                        if isinstance(meta.get("model"), str):
                            reported_model = meta["model"]
                            if kind == "turn.completed" and not model_served:
                                model_served = reported_model
            if kind == "item.completed":
                item = event["item"]
                if item["type"] == "agent_message":
                    final = item["text"]
                elif item["type"] == "error":
                    # Codex may emit a startup diagnostic before a successful tool-free turn.
                    diagnostic = item.get("message", "")
                elif item["type"] != "reasoning":
                    used_tool = True
            elif kind == "turn.completed":
                usage = event.get("usage")
            elif kind == "turn.failed":
                error = event.get("error", {}).get("message") or "Codex turn failed"
            elif kind == "error":
                diagnostic = event.get("message", "")
        if result.returncode or error:
            detail = (" ".join(filter(None, (error, diagnostic))) or result.stderr.strip()
                      or "Codex exited without a diagnostic")[-1200:]
            if any(term in detail.lower() for term in ("usage limit", "usage_limit", "quota exceeded", "out of credits")):
                raise UsageLimitReached(detail)
            if any(term in detail.lower() for term in ("rate limit", "too many requests", "429")):
                raise RateLimited(detail)
            if any(term in detail.lower() for term in ("stream disconnected", "connection reset", "timed out")):
                raise TransientError(detail)
            raise FatalError(detail)
        if used_tool or final is None or usage is None:
            raise FatalError("Codex did not complete an isolated model turn with usage data.")
        cached = usage.get("cached_input_tokens", 0)
        written = usage.get("cache_write_input_tokens", 0)
        return ProviderResponse(text=final, raw={"usage": usage, "auth": "chatgpt",
                                "reported_model": reported_model, "event_types": sorted(event_types)},
                                input_tokens=max(0, usage["input_tokens"] - cached - written),
                                output_tokens=usage["output_tokens"], cache_read_tokens=cached,
                                cache_write_tokens=written, model_served=model_served, stop_reason="end_turn")
