#!/usr/bin/env python3
"""Minimal ccline-style Nerd Font statusLine renderer for Antigravity CLI (agy)."""

import json
import os
import subprocess
import sys


def get_short_commit(cwd: str) -> str:
    """Return short git commit hash for cwd, or empty string."""
    if not cwd:
        return ""
    try:
        res = subprocess.run(
            ["git", "-C", cwd, "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            timeout=1,
        )
        return res.stdout.strip() if res.returncode == 0 else ""
    except Exception:
        return ""


def fmt_tokens(tokens: float) -> str:
    """Format token count compactly (e.g. 104k, 1.2M)."""
    if tokens >= 1_000_000:
        return f"{tokens / 1_000_000:.1f}M"
    if tokens >= 1_000:
        return f"{round(tokens / 1_000)}k"
    return str(round(tokens))


def fmt_reset(seconds: object, name: str) -> str:
    """Format reset_in_seconds at hour precision for 5h or day precision for weekly."""
    if seconds is None:
        return ""
    try:
        total = max(0, int(float(seconds)))
    except (TypeError, ValueError):
        return ""
    if "weekly" in name:
        return f"{total // 86400}d"
    if "5h" in name:
        return f"{total // 3600}h"
    return f"{total // 86400}d" if total >= 86400 else f"{total // 3600}h"


def fmt_quota_entry(name: str, info: dict) -> str:
    """Format a single quota bucket with color and optional reset countdown."""
    if not isinstance(info, dict):
        return ""
    if info.get("disabled"):
        return "\033[90moff\033[0m"
    if "remaining_fraction" not in info or info["remaining_fraction"] is None:
        return ""
    pct = round(float(info["remaining_fraction"]) * 100)
    color = "\033[38;5;203m" if pct <= 20 else ("\033[38;5;216m" if pct <= 50 else "\033[38;5;153m")
    text = f"{color}{pct}%\033[0m"
    if pct < 100:
        reset = fmt_reset(info.get("reset_in_seconds"), name)
        if reset:
            text += f"\033[90m·{reset}\033[0m"
    return text


def fmt_quota(quota: dict) -> str:
    """Format quota entries grouped as G[...] and 3P[...] with countdowns."""
    if not isinstance(quota, dict) or not quota:
        return ""

    groups = {"G": {}, "3P": {}}
    others = []
    for name, info in quota.items():
        val = fmt_quota_entry(name, info)
        if not val:
            continue
        if name.startswith("gemini-"):
            groups["G"][name[len("gemini-"):]] = val
        elif name.startswith("3p-"):
            groups["3P"][name[len("3p-"):]] = val
        else:
            others.append(f"{name}:{val}")

    rendered = []
    sep = " \033[90m/\033[0m "
    for label in ("G", "3P"):
        buckets = groups[label]
        if not buckets:
            continue
        if set(buckets) == {"5h", "weekly"}:
            body = f"{buckets['5h']}{sep}{buckets['weekly']}"
        else:
            ordered = sorted(buckets.items(), key=lambda kv: (0 if kv[0] == "5h" else (1 if kv[0] == "weekly" else 2), kv[0]))
            body = sep.join(f"{'w' if k == 'weekly' else k}:{v}" for k, v in ordered)
        rendered.append(f"\033[38;5;252m{label}\033[90m[\033[0m{body}\033[90m]\033[0m")

    rendered.extend(others)
    return " ".join(rendered)


def main() -> None:
    try:
        data = json.load(sys.stdin)
    except Exception:
        return

    model_info = data.get("model") or {}
    model = model_info.get("display_name") or model_info.get("id") or "unknown"

    cwd = data.get("cwd") or ""
    dirname = os.path.basename(cwd.rstrip("/")) or cwd

    vcs = data.get("vcs") or {}
    branch = vcs.get("branch") or ""
    dirty = bool(vcs.get("dirty"))
    commit = get_short_commit(cwd) if (branch or cwd) else ""

    ctx = data.get("context_window") or {}
    ctx_pct = ctx.get("used_percentage")
    ctx_size = ctx.get("context_window_size") or 0

    segments = [f"\033[36m\uf4f8 {model}\033[0m"]
    if dirname:
        segments.append(f"\033[93m\uf07c {dirname}\033[0m")

    if branch or commit:
        git_parts = [p for p in (branch, f"@{commit}" if commit else "") if p]
        dirty_mark = " \033[33m●\033[0m" if dirty else ""
        segments.append(f"\033[35m\ue725 {' '.join(git_parts)}\033[0m{dirty_mark}")

    if ctx_pct is not None:
        pct_float = float(ctx_pct)
        pct_val = round(pct_float)
        c_color = "\033[31m" if pct_val >= 80 else ("\033[33m" if pct_val >= 50 else "\033[32m")
        if ctx_size:
            used_tok = fmt_tokens(pct_float * float(ctx_size) / 100.0)
            ctx_text = f"{pct_val}% · {used_tok} tokens"
        else:
            ctx_text = f"{pct_val}%"
        segments.append(f"{c_color}\uf200 {ctx_text}\033[0m")

    q_str = fmt_quota(data.get("quota"))
    if q_str:
        segments.append(f"\033[38;5;252m\uf0e7\033[0m {q_str}")

    mode = (data.get("cycle_mode") or "").strip()
    if mode:
        m_style = {
            "auto": ("\033[38;5;208m", "\uf135"),
            "plan": ("\033[38;5;141m", "\ueab3"),
            "accept-edits": ("\033[38;5;39m", "\U000f03eb"),
        }.get(mode, ("\033[97m", "\uf085"))
        segments.append(f"{m_style[0]}{m_style[1]} {mode}\033[0m")

    print(" \033[90m|\033[0m ".join(segments))


if __name__ == "__main__":
    main()
