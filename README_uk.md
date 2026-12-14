# Огляд Tricoteuses

Статичні HTML-сторінки зі списком публічних організацій і проєктів [git.tricoteuses.fr](https://git.tricoteuses.fr) з описами французькою та українською мовами.

Потрібен [uv](https://docs.astral.sh/uv/). uv встановлює Python 3.10+ і залежності під час першого запуску.

## Використання

```
uv run generate.py
uv run translate.py
uv run generate.py
```

`translate.py` використовує ваші облікові дані Google (див. нижче). Якщо натомість використовуєте ключ сервісного облікового запису, передайте `--google-credentials PATH_TO_KEY.json`.

1. `generate.py` читає Forgejo API і записує `data/organizations.json` та сторінки в `output/`. Український текст показується як «ще не перекладено», доки не виконано крок 2.
2. `translate.py` перекладає французькі описи через Google і зберігає їх у `cache/translations.json`. Надсилаються лише нові тексти, тож повторний запуск безпечний.
3. Знову запустіть `generate.py`, щоб додати переклади на сторінки.

Відкрийте `output/index.html` у браузері.

### Заповнення кешу через GitHub Copilot CLI замість Google

Крок 2 можна замінити GitHub Copilot CLI, який записує українські переклади прямо в `cache/translations.json`. На цьому шляху Google не викликається. Потрібен одноразовий `copilot login`.

```
uv run generate.py
copilot -p "Read data/organizations.json. Collect the description of every organization and project that is not empty. Read cache/translations.json, a JSON object that maps French text to Ukrainian text. For each collected French description that is not already a key, add it with a natural Ukrainian translation as its value. Keep existing entries and keys unchanged. Write the result to cache/translations.json as JSON with 2-space indent, sorted keys, non-ASCII characters not escaped, and a trailing newline." -s --allow-tool 'read(**)' --allow-tool 'write'
uv run generate.py
```

- Ключі мають бути точним французьким текстом. Інакше `generate.py` показуватиме «ще не перекладено» для цих описів.
- Перевірте результат: у кеші має бути один запис для кожного непорожнього опису. Copilot може пропустити записи у великому файлі, тож за потреби повторіть команду.
- Переклади Copilot не перевіряє Google. Перегляньте їх перед публікацією.

## API

**Forgejo API** (`https://git.tricoteuses.fr/api/v1`): публічний, ключ не потрібен. `generate.py` читає `/orgs` і `/orgs/{name}/repos`. Приватні, форки, дзеркала та архівні репозиторії пропускаються.

**Google Cloud Translation API v3 (Advanced)** (через бібліотеку `google-cloud-translate`): API-ключ v3 не приймає. Оберіть один із способів автентифікації.

Варіант A: ваш обліковий запис Google (за замовчуванням)

1. Встановіть [gcloud CLI](https://cloud.google.com/sdk/docs/install) і виконайте `gcloud auth application-default login`.
2. Виконайте `gcloud config set project PROJECT_ID`, обравши проєкт з увімкненим білінгом.
3. Виконайте `gcloud auth application-default set-quota-project PROJECT_ID`.
4. Увімкніть Cloud Translation API для цього проєкту і надайте вашому обліковому запису роль Cloud Translation API User (`roles/cloudtranslate.user`).
5. Запустіть `uv run translate.py`. Облікові дані також беруться з `GOOGLE_APPLICATION_CREDENTIALS`, якщо ця змінна встановлена.

Варіант B: файл ключа сервісного облікового запису

1. У Google Cloud Console створіть або оберіть проєкт, увімкніть білінг і Cloud Translation API.
2. У розділі IAM & Admin > Service Accounts створіть сервісний обліковий запис з роллю Cloud Translation API User (`roles/cloudtranslate.user`).
3. Відкрийте обліковий запис, перейдіть на вкладку Keys і створіть ключ у форматі JSON. Збережіть файл поза репозиторієм.
4. Передайте шлях через `--google-credentials` або встановіть змінну `GOOGLE_TRANSLATE_CREDENTIALS`. Ідентифікатор проєкту береться з файлу ключа. Не додавайте файл ключа до репозиторію.

Переклад завжди з французької на українську. Google тарифікує за символи, тому кеш не дозволяє платити двічі за один і той самий текст. Якщо Google повідомляє про перевищення квоти (`429`), `translate.py` автоматично чекає і повторює запит. Якщо помилка повторюється, запустіть скрипт пізніше: збережені переклади зберігаються. Щоб перекласти все заново, видаліть `cache/translations.json`.

## Розробка

Залежності керуються через uv: `pyproject.toml` містить їх список, а `uv.lock` фіксує версії. Команда `uv sync` створює `.venv/` без запуску скрипта. У Zed оберіть інтерпретатор `.venv`, щоб редактор бачив імпорти Google.

### Переклад README за допомогою GitHub Copilot CLI

Потрібен [GitHub Copilot CLI](https://docs.github.com/en/copilot/how-tos/copilot-cli) (один раз виконайте `copilot login`). Запускайте з кореня проєкту:

```
copilot -p "Translate README.md into Ukrainian and save it as README_uk.md. Keep the Markdown structure, links, code blocks, commands and file names unchanged; translate only the prose." -s --allow-tool 'read(**)' --allow-tool 'write'
```

Ця команда перезаписує `README_uk.md`. Перегляньте зміни перед комітом.

## Результат

- `output/index.html`: усі організації.
- `output/orgs/<name>.html`: окрема сторінка для кожної організації зі списком її проєктів.
