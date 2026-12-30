# dedupe.py

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
![Python](https://img.shields.io/badge/Python-3.8%2B-blue)

Поиск дубликатов файлов на смартфоне (Android/Termux) по **содержимому** (SHA-256).  
Находит одинаковые файлы, даже если они называются по-разному, и **перемещает** лишние копии в карантин `_duplicates`, ничего не удаляя безвозвратно.

---

## Возможности

- Сравнение по **SHA-256**, а не по имени — ловит `photo.jpg` и `IMG_2024.jpg` с одинаковым содержимым.
- Группировка по размеру перед хешированием — быстро на больших папках.
- **Интерактивное перемещение**: файлы нумеруются, вы вводите номера, подтверждаете — лишние копии уезжают в `_duplicates`.
- **Ничего не удаляется**: файлы можно вернуть командой `--restore`.
- **Логирование** всех действий в `dedupe.log` — видно, что и куда перемещено.
- `--dry-run` — показать, что было бы сделано, ничего не трогая.
- `--exclude` — пропустить тяжёлые/системные папки (`Android/data`, `.thumbnails` и т.п.).
- Только стандартная библиотека Python — ничего устанавливать не нужно.

---

## Установка

### Android (Termux)

```bash
pkg install python
termux-setup-storage

git clone https://github.com/JeBance/dedupe.py.git
cd dedupe.py

chmod +x dedupe.py
```

Если `git` не установлен:

```bash
pkg install git
```

### Десктоп (Linux / macOS / Windows)

Нужен только Python 3.8+. Скачайте `dedupe.py` или клонируйте репозиторий:

```bash
git clone https://github.com/JeBance/dedupe.py.git
cd dedupe.py
chmod +x dedupe.py
```

---

## Быстрый старт

```bash
# 1. Посмотреть, что будет (безопасно, ничего не меняет)
./dedupe.py ~/storage/shared/Download --dry-run

# 2. Запустить интерактивно и переместить лишние копии
./dedupe.py ~/storage/shared/Download
```

На десктопе вместо `~/storage/shared/Download` укажите свою папку.

---

## Использование

```
./dedupe.py <root> [опции]
```

| Опция | Описание |
|---|---|
| `<root>` | Папка для сканирования (обязательно) |
| `--min-size N` | Игнорировать файлы меньше N байт (по умолчанию `1`) |
| `--dest PATH` | Куда перемещать дубликаты (по умолчанию `<root>/_duplicates`) |
| `--dry-run` | Только показать, что было бы перемещено, без интерактива |
| `--exclude a,b,c` | Пропустить папки/шаблоны через запятую |
| `--log PATH` | Путь к лог-файлу (по умолчанию `dedupe.log` рядом со скриптом) |
| `--restore` | Вернуть файлы из `_duplicates` обратно по записям из лога |
| `--auto-from PATH` | Папка-источник внутри `root`: автоматически переместить все файлы из неё, дублирующие файлы вне неё (без интерактива) |

---

## Как это работает

1. Скрипт обходит `<root>`, группирует файлы по размеру.
2. Файлы, у которых есть «сосед» того же размера, хешируются (SHA-256).
3. Группы с одинаковым хешем выводятся на экран — каждый файл получает **сквозной номер** `[ 1]`, `[ 2]`, …
4. Вы вводите номера лишних копий (`3` или `3,7,12` или `3 7 12`), подтверждаете `y`.
5. Файлы **перемещаются** в `_duplicates` с сохранением относительного пути. При коллизии имён добавляется `_1`, `_2`, …
6. Действие пишется в `dedupe.log`.

Папка `_duplicates` исключается из сканирования, поэтому повторный запуск не находит дубликаты внутри карантина.

---

## Примеры

### Поиск дубликатов

```
$ ./dedupe.py ~/storage/shared/Download
Сканирую: /data/data/com.termux/files/home/storage/shared/Download ...

============================================================

Группа 1 — 2.3 MB × 3
  [  1] /storage/shared/Download/photo.jpg
  [  2] /storage/shared/Download/photo(1).jpg
  [  3] /storage/shared/Download/backup/photo.jpg

Группа 2 — 512.0 KB × 2
  [  4] /storage/shared/Download/doc.pdf
  [  5] /storage/shared/Download/doc_copy.pdf

============================================================
Дубликаты будут перемещены в: /storage/shared/Download/_duplicates
Введите номер(а) файлов для перемещения (например: 3 или 3,7,12).
Пустой ввод или 'q' — выход.

Номера для перемещения: 2,3
Будут перемещены в _duplicates:
  [2] /storage/shared/Download/photo(1).jpg
  [3] /storage/shared/Download/backup/photo.jpg
Подтвердить перемещение? [y/N]: y
  Перемещён [2] -> /storage/shared/Download/_duplicates/photo(1).jpg
  Перемещён [3] -> /storage/shared/Download/_duplicates/backup/photo.jpg

Перемещено: 2, освобождено 4.6 MB.

Оставшиеся файлы:
  [  1] /storage/shared/Download/photo.jpg
  [  4] /storage/shared/Download/doc.pdf
  [  5] /storage/shared/Download/doc_copy.pdf

Номера для перемещения: q
Выход.
```

### Предварительный просмотр

```
$ ./dedupe.py ~/storage/shared/Download --dry-run
Сканирую: /storage/shared/Download ...

...
============================================================
[DRY-RUN] Ничего не будет перемещено. Карантин: /storage/shared/Download/_duplicates

Все кандидаты на перемещение:
  [  1] /storage/shared/Download/photo.jpg  ->  /storage/shared/Download/_duplicates/photo.jpg
  [  2] /storage/shared/Download/photo(1).jpg  ->  /storage/shared/Download/_duplicates/photo(1).jpg
  ...
```

### Исключение папок

```bash
./dedupe.py /storage/emulated/0 --exclude Android/data,Android/obb,.thumbnails
```

Исключённые директории не обходятся вообще — сканирование быстрее.

### Автоматическое удаление дубликатов из подпапки

Если известно, что в одной подпапке лежат только повторы, а эталон — остальное дерево:

```bash
./dedupe.py ~/storage/shared/Music \
    --auto-from ~/storage/shared/Music/Macbook \
    --dry-run
```

- Эталон — файлы вне Macbook (корень Music и другие подпапки).
- В карантин уходят только файлы из Macbook, у которых есть копия в эталоне.
- Дубликаты внутри Macbook между собой не трогаются.
- --dry-run показывает список без перемещения.

### Возврат файлов из карантина

```bash
./dedupe.py ~/storage/shared/Download --restore
```

```
Восстановление из: /storage/shared/Download/_duplicates
Найдено записей MOVED: 2, к восстановлению: 2
  Восстановлен: /storage/shared/Download/_duplicates/photo(1).jpg -> /storage/shared/Download/photo(1).jpg
  Восстановлен: /storage/shared/Download/_duplicates/backup/photo.jpg -> /storage/shared/Download/backup/photo.jpg

Восстановлено: 2
```

Если на исходном месте уже есть файл, восстановленный получит суффикс `_restored` (и `_restored_1`, `_restored_2` при повторных коллизиях).

Посмотреть, что будет восстановлено, без действий:

```bash
./dedupe.py ~/storage/shared/Download --restore --dry-run
```

---

## Логирование

Все действия пишутся в `dedupe.log` рядом со скриптом (или в путь из `--log`):

```
2026-12-30 14:05:12 | SCAN START | root=/storage/shared/Download | dry_run=False | min_size=1 | excludes=[]
2026-12-30 14:05:20 | SCAN END | groups=2 | wasted=4.6 MB
2026-12-30 14:06:01 | MOVED | [2] /storage/shared/Download/photo(1).jpg -> /storage/shared/Download/_duplicates/photo(1).jpg
2026-12-30 14:06:01 | MOVED | [3] /storage/shared/Download/backup/photo.jpg -> /storage/shared/Download/_duplicates/backup/photo.jpg
```

При `--dry-run` пишутся строки `DRY-RUN | [n] src -> dst`.

> **Важно:** `--restore` опирается на записи `MOVED` в логе. Если запускали с `--log /custom/path.log`, при восстановлении укажите тот же путь.

---

## Важно / Дисклеймер

- **Сначала `--dry-run`.** Посмотрите, что скрипт собирается сделать, прежде чем запускать интерактивный режим.
- **Делайте бэкап** важных данных перед массовыми операциями.
- Скрипт **не удаляет** файлы — перемещает в `_duplicates`. Но перемещение — тоже изменение файловой системы; ответственность за результат на вас.
- **Симлинки пропускаются** — скрипт не трогает ссылки.
- **`_duplicates` исключается из сканирования**, но если вы переименуете карантин, при следующем запуске он будет просканирован как обычная папка.
- Скрипт использует только стандартную библиотеку Python и работает офлайн. Никакие данные никуда не отправляются.

---

## Требования

- Python **3.8+**
- Стандартная библиотека (ничего устанавливать не нужно)
- Android/Termux или любой десктоп с Python

---

## Лицензия

[MIT](LICENSE)