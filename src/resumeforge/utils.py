"""Shared utilities: logging, path resolution, token tracking, retry decorator."""

from __future__ import annotations

import functools
import logging
import time
from pathlib import Path
from typing import Callable, TypeVar

from rich.console import Console
from rich.logging import RichHandler

# ── Console & Logger ──────────────────────────────────────────────────────────

console = Console()

logging.basicConfig(
    level=logging.INFO,
    format="%(message)s",
    handlers=[RichHandler(console=console, show_time=False, show_path=False)],
)
log = logging.getLogger("resumeforge")


# ── Path Helpers ──────────────────────────────────────────────────────────────

def project_root() -> Path:
    """Return the project root (directory containing pyproject.toml)."""
    here = Path(__file__).resolve()
    for parent in [here, *here.parents]:
        if (parent / "pyproject.toml").exists():
            return parent
    return Path.cwd()


def resume_rules_path() -> Path:
    return project_root() / "RESUME_RULES.md"


def output_dir() -> Path:
    d = project_root() / "output"
    d.mkdir(exist_ok=True)
    return d


def base_resumes_dir() -> Path:
    return project_root() / "base_resumes"


def read_resume_rules() -> str:
    """Read RESUME_RULES.md fresh from disk. Never cached — user may edit between runs."""
    path = resume_rules_path()
    if not path.exists():
        raise FileNotFoundError(f"RESUME_RULES.md not found at {path}")
    return path.read_text(encoding="utf-8")


# ── Token Usage Logger ────────────────────────────────────────────────────────

class TokenUsage:
    def __init__(self) -> None:
        self.calls: list[dict] = []

    def record(self, call_name: str, input_tokens: int, output_tokens: int) -> None:
        entry = {
            "call": call_name,
            "input": input_tokens,
            "output": output_tokens,
            "total": input_tokens + output_tokens,
        }
        self.calls.append(entry)
        # Rough cost estimate: claude-sonnet-4-6 = $3/1M in, $15/1M out
        cost = (input_tokens / 1_000_000 * 3.0) + (output_tokens / 1_000_000 * 15.0)
        log.info(
            f"[tokens] {call_name}: {input_tokens:,} in + {output_tokens:,} out "
            f"= {input_tokens + output_tokens:,} total (~${cost:.4f})"
        )

    def summary(self) -> str:
        if not self.calls:
            return "No API calls recorded."
        total_in = sum(c["input"] for c in self.calls)
        total_out = sum(c["output"] for c in self.calls)
        total_cost = (total_in / 1_000_000 * 3.0) + (total_out / 1_000_000 * 15.0)
        return (
            f"Total tokens: {total_in:,} in + {total_out:,} out "
            f"= {total_in + total_out:,} (~${total_cost:.4f})"
        )


# Module-level singleton
token_usage = TokenUsage()


# ── Retry Decorator ───────────────────────────────────────────────────────────

F = TypeVar("F", bound=Callable)


def retry(
    max_attempts: int = 3,
    backoff_base: float = 2.0,
    retryable_exceptions: tuple = (Exception,),
) -> Callable[[F], F]:
    """
    Exponential-backoff retry decorator.

    Usage:
        @retry(max_attempts=3, backoff_base=2.0, retryable_exceptions=(RateLimitError,))
        def my_api_call(): ...
    """
    def decorator(func: F) -> F:
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            last_exc: Exception | None = None
            for attempt in range(1, max_attempts + 1):
                try:
                    return func(*args, **kwargs)
                except retryable_exceptions as exc:
                    last_exc = exc
                    if attempt == max_attempts:
                        break
                    wait = backoff_base ** (attempt - 1)
                    log.warning(
                        f"{func.__name__} attempt {attempt}/{max_attempts} failed: {exc}. "
                        f"Retrying in {wait:.1f}s..."
                    )
                    time.sleep(wait)
            raise last_exc  # type: ignore[misc]
        return wrapper  # type: ignore[return-value]
    return decorator


# ── Text Helpers ──────────────────────────────────────────────────────────────

def normalize_for_match(text: str) -> str:
    """Lowercase + collapse hyphens/underscores for fuzzy comparison."""
    return text.lower().replace("-", "").replace("_", "").replace(" ", "")


def count_words(text: str) -> int:
    return len(text.split())


def strip_bullets(text: str) -> str:
    """Remove leading bullet characters from a line."""
    return text.lstrip("•·-–—* ").strip()
