#!/usr/bin/env python3
"""Translate organization and project descriptions from French to Ukrainian.

Reads data/organizations.json written by generate.py and stores the translations
in cache/translations.json using the Google Cloud Translation API (v3, Advanced).
Only the texts missing from the cache are sent to Google.
"""

import argparse
import json
import os
import sys
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import TypeVar

import google.auth
from google.api_core import exceptions as google_exceptions
from google.auth import exceptions as auth_exceptions
from google.cloud import translate_v3 as translate
from google.oauth2 import service_account

SOURCE_LANG = "fr"
TARGET_LANG = "uk"
BATCH_SIZE = 128
MAX_BATCH_CHARS = 3_000
CREDENTIALS_ENV_VAR = "GOOGLE_TRANSLATE_CREDENTIALS"
CLOUD_PLATFORM_SCOPE = "https://www.googleapis.com/auth/cloud-platform"
RETRY_ATTEMPTS = 5
RETRY_DELAY_SECONDS = 10

ROOT_DIR = Path(__file__).resolve().parent
DATA_PATH = ROOT_DIR / "data" / "organizations.json"
CACHE_PATH = ROOT_DIR / "cache" / "translations.json"

T = TypeVar("T")


class TranslationError(Exception):
    """A failure that stops the run; translations already cached are kept."""


def load_cache() -> dict[str, str]:
    if not CACHE_PATH.exists():
        return {}
    return json.loads(CACHE_PATH.read_text(encoding="utf-8"))


def save_cache(cache: dict[str, str]) -> None:
    CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = CACHE_PATH.with_suffix(".json.tmp")
    temporary_path.write_text(
        json.dumps(cache, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    os.replace(temporary_path, CACHE_PATH)


def load_descriptions() -> list[str]:
    if not DATA_PATH.exists():
        raise TranslationError(f"{DATA_PATH} not found; run generate.py first")
    organizations = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    descriptions = []
    for org in organizations:
        descriptions.append(org["description"])
        descriptions.extend(project["description"] for project in org["projects"])
    return descriptions


def make_client(credentials_path: Path | None) -> tuple[translate.TranslationServiceClient, str]:
    if credentials_path is None:
        try:
            credentials, project_id = google.auth.default(scopes=[CLOUD_PLATFORM_SCOPE])
        except auth_exceptions.DefaultCredentialsError as error:
            raise TranslationError(f"no Google credentials found: {error}") from error
        if not project_id:
            raise TranslationError("no Google Cloud project found; run 'gcloud config set project PROJECT_ID'")
    else:
        try:
            info = json.loads(credentials_path.read_text(encoding="utf-8"))
            credentials = service_account.Credentials.from_service_account_info(info, scopes=[CLOUD_PLATFORM_SCOPE])
            project_id = info["project_id"]
        except (OSError, ValueError, KeyError) as error:
            raise TranslationError(f"cannot read service account key {credentials_path}: {error}") from error
    client = translate.TranslationServiceClient(credentials=credentials)
    return client, f"projects/{project_id}/locations/global"


def is_retryable(error: google_exceptions.GoogleAPICallError) -> bool:
    return isinstance(error, (google_exceptions.ResourceExhausted, google_exceptions.ServiceUnavailable))


def call_with_retries(call: Callable[[], T]) -> T:
    """Run the call, retrying rate-limited responses with a growing delay."""
    for attempt in range(1, RETRY_ATTEMPTS + 1):
        try:
            return call()
        except google_exceptions.GoogleAPICallError as error:
            if not is_retryable(error) or attempt == RETRY_ATTEMPTS:
                raise TranslationError(f"Google Translate failed: {error}") from error
            delay = RETRY_DELAY_SECONDS * 2 ** (attempt - 1)
            print(f"Google Translate rate limit reached ({error.code}); retrying in {delay}s...")
            time.sleep(delay)
    raise AssertionError("unreachable")


def translate_batch(client: translate.TranslationServiceClient, parent: str, texts: list[str]) -> list[str]:
    response = call_with_retries(
        lambda: client.translate_text(
            parent=parent,
            contents=texts,
            mime_type="text/plain",
            source_language_code=SOURCE_LANG,
            target_language_code=TARGET_LANG,
        )
    )
    translated = [item.translated_text for item in response.translations]
    if len(translated) != len(texts):
        raise TranslationError("Google Translate returned a different number of translations than requested.")
    return translated


def make_batches(texts: list[str]) -> Iterator[list[str]]:
    batch: list[str] = []
    batch_chars = 0
    for text in texts:
        if batch and (len(batch) >= BATCH_SIZE or batch_chars + len(text) > MAX_BATCH_CHARS):
            yield batch
            batch, batch_chars = [], 0
        batch.append(text)
        batch_chars += len(text)
    if batch:
        yield batch


def translate_missing(
    texts: list[str], client: translate.TranslationServiceClient, parent: str, cache: dict[str, str]
) -> None:
    pending = sorted({text for text in texts if text and text not in cache})
    if not pending:
        print("Nothing new to translate.")
        return
    done = 0
    for batch in make_batches(pending):
        cache.update(zip(batch, translate_batch(client, parent, batch)))
        save_cache(cache)
        done += len(batch)
        print(f"Translated {done}/{len(pending)} new texts")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Translate organization and project descriptions into Ukrainian with the Google Cloud Translation API (v3)."
    )
    parser.add_argument(
        "--google-credentials",
        metavar="PATH",
        default=os.environ.get(CREDENTIALS_ENV_VAR),
        help=f"path to a service account JSON key file (defaults to the {CREDENTIALS_ENV_VAR} environment variable; "
        "if neither is set, Application Default Credentials are used, e.g. from 'gcloud auth application-default login')",
    )
    args = parser.parse_args()

    try:
        texts = load_descriptions()
        cache = load_cache()
        credentials_path = Path(args.google_credentials) if args.google_credentials else None
        client, parent = make_client(credentials_path)
        translate_missing(texts, client, parent, cache)
    except (TranslationError, OSError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1

    print(f"Translations are up to date in {CACHE_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
