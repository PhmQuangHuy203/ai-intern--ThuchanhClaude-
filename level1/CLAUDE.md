# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

`itsdangerous` (Pallets) signs data so it can be passed to untrusted environments (cookies, URLs, tokens) and verified when it comes back. Pure Python, no runtime dependencies, `requires-python >= 3.10`, source in `src/itsdangerous/`, tests in `tests/test_itsdangerous/`.

## Commands

The project uses `uv` + `tox` (see `pyproject.toml`, `[tool.tox]`). CI runs exactly these via `uv run --locked tox run -e ...`.

```bash
uv sync                                   # create .venv with dev/tests/typing groups
uv run pytest                             # run all tests
uv run pytest tests/test_itsdangerous/test_timed.py::TestTimestampSigner -v   # single test class/test
uv run tox run -e py3.12                  # tests in an isolated env for one Python version
uv run tox run -e typing                  # mypy (strict) + pyright on src/
uv run tox run -e style                   # pre-commit: ruff lint + ruff format, etc.
uv run tox run -e docs                    # sphinx build with -W (warnings are errors)
```

- pytest is configured with `filterwarnings = ["error"]`: any warning fails the test run.
- Time-dependent tests use `freezegun`.
- Ruff uses `force-single-line` isort imports; `__init__.py` re-exports every public name as `from .x import Name as Name`, so new public API must be added there in the same style.
- `uv.lock` is committed; don't upgrade dependencies unless asked.

## Architecture

Three layers, each wrapping the one below:

1. **`signer.py` – `Signer`**: signs raw bytes. `sign(value)` → `value + sep + base64(signature)`; `unsign()` verifies with constant-time comparison and raises `BadSignature`.
   - The signing key is derived from `secret_key` + `salt` via `derive_key()` (`key_derivation`: `concat`, `django-concat` (default), `hmac`, `none`).
   - The signature itself comes from a pluggable `SigningAlgorithm` (`HMACAlgorithm` with `digest_method`, default SHA-1; `NoneAlgorithm`).
   - `secret_key` may be a list (oldest → newest) for **key rotation**: sign with the newest, try all when unsigning.
2. **`timed.py` – `TimestampSigner`**: subclasses `Signer`, appends a base64 timestamp before signing; `unsign(max_age=...)` raises `SignatureExpired` / `BadTimeSignature`.
3. **`serializer.py` – `Serializer`**: `dumps(obj)` / `loads(s)` = data serializer (default `json`) + a `Signer` instance from `make_signer()`. `loads` iterates `iter_unsigners()` (the main signer plus `fallback_signers`) so old signing configs keep verifying. `TimedSerializer` (in `timed.py`) swaps in `TimestampSigner` and adds `max_age`.

`url_safe.py` adds `URLSafeSerializerMixin` (compact JSON via `_json.py`, optional zlib compression marked by a leading `.`, URL-safe base64) and combines it into `URLSafeSerializer` / `URLSafeTimedSerializer`. `encoding.py` holds `want_bytes` and the base64 helpers used everywhere. `exc.py` defines the exception hierarchy rooted at `BadData` (`BadSignature` → `BadTimeSignature` → `SignatureExpired`, `BadHeader`, `BadPayload`); `BadPayload` means the signature was valid but deserializing failed.

## Quy tắc riêng
- Luôn trả lời bằng tiếng Việt.
- Không sửa file trong src/ khi chưa hỏi tôi.
- Chạy test bằng: docker compose run --rm dev pytest -q (chạy từ thư mục level1).
