# Tricoteuses overview

Static HTML pages listing the public organizations and projects of [git.tricoteuses.fr](https://git.tricoteuses.fr), with descriptions in French and Ukrainian.

Requires [uv](https://docs.astral.sh/uv/). uv installs Python 3.10+ and the dependencies on first run.

## Usage

```
uv run generate.py
uv run translate.py
uv run generate.py
```

`translate.py` uses your Google credentials (see below). With a service account key instead, pass `--google-credentials PATH_TO_KEY.json`.

1. `generate.py` reads the Forgejo API and writes `data/organizations.json` and the pages in `output/`. Ukrainian text is shown as "not translated yet" until step 2.
2. `translate.py` translates the French descriptions with Google and saves them to `cache/translations.json`. Only new texts are sent, so rerunning is safe.
3. Run `generate.py` again to add the translations to the pages.

Open `output/index.html` in a browser.

### Filling the cache with GitHub Copilot CLI instead of Google

You can replace step 2 with GitHub Copilot CLI, which writes the Ukrainian translations straight into `cache/translations.json`. Google is not called on this path. Requires `copilot login` once.

```
uv run generate.py
copilot -p "Read data/organizations.json. Collect the description of every organization and project that is not empty. Read cache/translations.json, a JSON object that maps French text to Ukrainian text. For each collected French description that is not already a key, add it with a natural Ukrainian translation as its value. Keep existing entries and keys unchanged. Write the result to cache/translations.json as JSON with 2-space indent, sorted keys, non-ASCII characters not escaped, and a trailing newline." -s --allow-tool 'read(**)' --allow-tool 'write'
uv run generate.py
```

- The keys must stay the exact French text. Otherwise `generate.py` shows "not translated yet" for those descriptions.
- Check the result: the cache should have one entry per non-empty description. Copilot may miss entries in a large file, so rerun the command if some are missing.
- Copilot translations are not checked by Google. Review them before publishing.

## APIs

**Forgejo API** (`https://git.tricoteuses.fr/api/v1`): public, no key needed. `generate.py` reads `/orgs` and `/orgs/{name}/repos`. Private, forked, mirrored and archived repositories are skipped.

**Google Cloud Translation API v3 (Advanced)** (through the `google-cloud-translate` library): v3 does not accept API keys. Use one of these authentication methods.

Option A: your Google account (default)

1. Install the [gcloud CLI](https://cloud.google.com/sdk/docs/install) and run `gcloud auth application-default login`.
2. Run `gcloud config set project PROJECT_ID`, choosing a project with billing enabled.
3. Run `gcloud auth application-default set-quota-project PROJECT_ID`.
4. Enable the Cloud Translation API for that project and give your account the Cloud Translation API User role (`roles/cloudtranslate.user`).
5. Run `uv run translate.py`. Credentials are also picked up from `GOOGLE_APPLICATION_CREDENTIALS` if it is set.

Option B: service account key file

1. In Google Cloud Console, create or choose a project, enable billing, and enable the Cloud Translation API.
2. Under IAM & Admin > Service Accounts, create a service account with the Cloud Translation API User role (`roles/cloudtranslate.user`).
3. Open the service account, go to Keys, and create a JSON key. Store the file outside the repository.
4. Pass the path with `--google-credentials` or set `GOOGLE_TRANSLATE_CREDENTIALS`. The project ID is read from the key file. Do not commit the key file to the repository.

Translation is always French to Ukrainian. Google bills per character, so the cache avoids paying twice for the same text. If Google reports a quota error (`429`), `translate.py` waits and retries automatically. If it still fails, rerun it later: the saved translations are kept. To re-translate everything, delete `cache/translations.json`.

## Development

Dependencies are managed with uv: `pyproject.toml` lists them and `uv.lock` pins the versions. Run `uv sync` to create `.venv/` without running a script. In Zed, select the `.venv` interpreter so the editor can resolve the Google imports.

### Translating the README with GitHub Copilot CLI

Requires the [GitHub Copilot CLI](https://docs.github.com/en/copilot/how-tos/copilot-cli) (`copilot login` once). Run from the project root:

```
copilot -p "Translate README.md into Ukrainian and save it as README_uk.md. Keep the Markdown structure, links, code blocks, commands and file names unchanged; translate only the prose." -s --allow-tool 'read(**)' --allow-tool 'write'
```

This overwrites `README_uk.md`. Review the diff before committing.

## Output

- `output/index.html`: all organizations.
- `output/orgs/<name>.html`: one page per organization, with its projects.
