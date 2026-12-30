#!/usr/bin/env python3
"""
dedupe.py — поиск дубликатов файлов по содержимому (SHA-256)
с интерактивным ПЕРЕМЕЩЕНИЕМ дубликатов в папку _duplicates,
автоматическим режимом --auto-from, восстановлением из карантина
и логированием.

Использование:
    python dedupe.py /path/to/folder
    python dedupe.py /path/to/folder --dry-run
    python dedupe.py /path/to/folder --min-size 1024
    python dedupe.py /path/to/folder --dest /path/to/quarantine
    python dedupe.py /path/to/folder --exclude Android/data,.thumbnails
    python dedupe.py /path/to/folder --restore
    python dedupe.py /path/to/folder --restore --dry-run
    python dedupe.py /path/to/Music --auto-from /path/to/Music/Macbook
    python dedupe.py /path/to/Music --auto-from /path/to/Music/Macbook --dry-run
"""

import argparse
import hashlib
import os
import re
import shutil
import sys
from collections import defaultdict
from datetime import datetime

CHUNK_SIZE = 1024 * 1024  # 1 MB


def log(message: str, log_path: str):
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(f"{ts} | {message}\n")
    except OSError as e:
        print(f"Не удалось записать в лог {log_path}: {e}", file=sys.stderr)


def file_hash(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(CHUNK_SIZE), b""):
            h.update(chunk)
    return h.hexdigest()


def is_excluded(path: str, root: str, excludes: list) -> bool:
    if not excludes:
        return False
    rel = os.path.relpath(path, root).replace(os.sep, "/")
    name = os.path.basename(path)
    for pat in excludes:
        pat = pat.strip().strip("/")
        if not pat:
            continue
        if pat in rel or pat == name:
            return True
    return False


def find_duplicates(root: str, min_size: int = 1, excludes=None):
    excludes = excludes or []
    by_size = defaultdict(list)
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [
            d for d in dirnames
            if d != "_duplicates"
            and not is_excluded(os.path.join(dirpath, d), root, excludes)
        ]
        for name in filenames:
            path = os.path.join(dirpath, name)
            if is_excluded(path, root, excludes):
                continue
            try:
                if os.path.islink(path):
                    continue
                size = os.path.getsize(path)
                if size < min_size:
                    continue
                by_size[size].append(path)
            except OSError:
                continue

    by_hash = defaultdict(list)
    for size, paths in by_size.items():
        if len(paths) < 2:
            continue
        for path in paths:
            try:
                by_hash[file_hash(path)].append(path)
            except OSError:
                continue

    return {h: p for h, p in by_hash.items() if len(p) > 1}


def find_duplicates_against(root: str, source_dir: str,
                            min_size: int = 1, excludes=None):
    """
    Эталон — файлы ВНЕ source_dir (в пределах root).
    Кандидаты — файлы ВНУТРИ source_dir.
    Возвращает dict: hash -> [пути-кандидаты] для тех хешей,
    что встречаются и в эталоне, и в source_dir.
    """
    excludes = excludes or []
    source_dir = os.path.abspath(source_dir)

    # 1. Эталон (вне source_dir)
    ref_by_size = defaultdict(list)
    for dirpath, dirnames, filenames in os.walk(root):
        abs_dir = os.path.abspath(dirpath)
        if os.path.basename(dirpath) == "_duplicates":
            continue
        dirnames[:] = [
            d for d in dirnames
            if not is_excluded(os.path.join(dirpath, d), root, excludes)
        ]
        if abs_dir == source_dir or abs_dir.startswith(source_dir + os.sep):
            continue
        for name in filenames:
            path = os.path.join(dirpath, name)
            if is_excluded(path, root, excludes):
                continue
            try:
                if os.path.islink(path):
                    continue
                size = os.path.getsize(path)
                if size < min_size:
                    continue
                ref_by_size[size].append(path)
            except OSError:
                continue

    # 2. Хеши эталона
    ref_hashes = {}
    for size, paths in ref_by_size.items():
        for p in paths:
            try:
                ref_hashes[file_hash(p)] = size
            except OSError:
                continue

    # 3. Кандидаты внутри source_dir
    candidates = defaultdict(list)
    for dirpath, dirnames, filenames in os.walk(source_dir):
        if os.path.basename(dirpath) == "_duplicates":
            continue
        dirnames[:] = [
            d for d in dirnames
            if not is_excluded(os.path.join(dirpath, d), root, excludes)
        ]
        for name in filenames:
            path = os.path.join(dirpath, name)
            if is_excluded(path, root, excludes):
                continue
            try:
                if os.path.islink(path):
                    continue
                size = os.path.getsize(path)
                if size < min_size:
                    continue
                if size not in ref_by_size:
                    continue
                h = file_hash(path)
                if h in ref_hashes:
                    candidates[h].append(path)
            except OSError:
                continue

    return dict(candidates)


def human_size(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024:
            return f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} PB"


def unique_dest_path(dest_dir: str, rel_path: str, suffix: str = "") -> str:
    target = os.path.join(dest_dir, rel_path)
    if suffix:
        base, ext = os.path.splitext(target)
        target = f"{base}{suffix}{ext}"
    base, ext = os.path.splitext(target)
    i = 1
    while os.path.exists(target):
        target = f"{base}_{i}{ext}"
        i += 1
    return target


def move_file(src: str, root: str, dest_dir: str) -> str:
    rel = os.path.relpath(src, root)
    if rel.startswith(".."):
        rel = os.path.basename(src)
    target = unique_dest_path(dest_dir, rel)
    os.makedirs(os.path.dirname(target), exist_ok=True)
    shutil.move(src, target)
    return target


# ---------- восстановление ----------

MOVED_RE = re.compile(r"MOVED \| \[\d+\] (.+?) -> (.+)$")


def parse_moved_log(log_path: str):
    entries = []
    if not os.path.exists(log_path):
        return entries
    with open(log_path, "r", encoding="utf-8") as f:
        for line in f:
            m = MOVED_RE.search(line.strip())
            if m:
                entries.append((m.group(1), m.group(2)))
    return entries


def restore(dest_dir: str, root: str, log_path: str, dry_run: bool = False):
    entries = parse_moved_log(log_path)
    if not entries:
        print(f"В логе {log_path} не найдено записей MOVED — восстанавливать нечего.")
        return

    pending = [(s, d) for s, d in entries if os.path.exists(d)]
    already = len(entries) - len(pending)

    if not pending:
        print(f"Все {len(entries)} перемещённых файлов уже на месте "
              f"(или карантин пуст).")
        return

    print(f"Найдено записей MOVED: {len(entries)}, "
          f"к восстановлению: {len(pending)}"
          + (f", уже на месте: {already}" if already else ""))

    restored = 0
    for src, dst in pending:
        if os.path.exists(src):
            target = unique_dest_path(os.path.dirname(src), os.path.basename(src),
                                      suffix="_restored")
        else:
            target = src

        if dry_run:
            print(f"  [DRY-RUN] {dst} -> {target}")
            log(f"DRY-RUN RESTORE | {dst} -> {target}", log_path)
        else:
            try:
                os.makedirs(os.path.dirname(target), exist_ok=True)
                shutil.move(dst, target)
                restored += 1
                print(f"  Восстановлен: {dst} -> {target}")
                log(f"RESTORED | {dst} -> {target}", log_path)
            except OSError as e:
                print(f"  Не удалось восстановить {dst}: {e}", file=sys.stderr)
                log(f"RESTORE ERROR | {dst}: {e}", log_path)

    if dry_run:
        print(f"\n[DRY-RUN] Будет восстановлено: {len(pending)}")
    else:
        print(f"\nВосстановлено: {restored}")


# ---------- интерактив ----------

def show_groups(dups, dest_dir: str, dry_run: bool):
    numbered = []
    num = 1
    print("\n" + "=" * 60)
    for i, (h, paths) in enumerate(dups.items(), 1):
        size = os.path.getsize(paths[0])
        print(f"\nГруппа {i} — {human_size(size)} × {len(paths)}")
        for p in paths:
            print(f"  [{num:3}] {p}")
            numbered.append((num, p))
            num += 1
    print("\n" + "=" * 60)
    if dry_run:
        print(f"[DRY-RUN] Ничего не будет перемещено. Карантин: {dest_dir}")
    else:
        print(f"Дубликаты будут перемещены в: {dest_dir}")
    return numbered


def interactive_move(dups, root: str, dest_dir: str, log_path: str):
    numbered = show_groups(dups, dest_dir, dry_run=False)
    print("Введите номер(а) файлов для перемещения (например: 3 или 3,7,12).")
    print("Пустой ввод или 'q' — выход.")

    while True:
        try:
            raw = input("\nНомера для перемещения: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nВыход.")
            return

        if raw == "" or raw.lower() in ("q", "quit", "exit"):
            print("Выход.")
            return

        tokens = raw.replace(";", ",").replace(" ", ",").split(",")
        nums = []
        bad = []
        for t in tokens:
            t = t.strip()
            if not t:
                continue
            if t.isdigit():
                nums.append(int(t))
            else:
                bad.append(t)

        if bad:
            print(f"Не понял: {', '.join(bad)}. Введите только числа.")
            continue

        existing = {n for n, _ in numbered}
        missing = [n for n in nums if n not in existing]
        if missing:
            print(f"Нет таких номеров: {', '.join(map(str, missing))}.")
            continue

        seen = set()
        nums = [n for n in nums if not (n in seen or seen.add(n))]

        print("\nБудут перемещены в _duplicates:")
        for n in nums:
            p = next(p for num_, p in numbered if num_ == n)
            print(f"  [{n}] {p}")
        confirm = input("Подтвердить перемещение? [y/N]: ").strip().lower()
        if confirm != "y":
            print("Отменено.")
            log(f"CANCELLED | user declined move of {nums}", log_path)
            continue

        moved = 0
        freed = 0
        for n in nums:
            p = next(p for num_, p in numbered if num_ == n)
            try:
                size = os.path.getsize(p)
                new_path = move_file(p, root, dest_dir)
                moved += 1
                freed += size
                print(f"  Перемещён [{n}] -> {new_path}")
                log(f"MOVED | [{n}] {p} -> {new_path}", log_path)
            except OSError as e:
                print(f"  Не удалось переместить [{n}] {p}: {e}", file=sys.stderr)
                log(f"ERROR | [{n}] {p}: {e}", log_path)

        print(f"\nПеремещено: {moved}, освобождено {human_size(freed)}.")

        numbered = [(n, p) for n, p in numbered if n not in set(nums)]

        if not numbered:
            print("Файлов больше не осталось.")
            return

        print("Оставшиеся файлы:")
        for n, p in numbered:
            print(f"  [{n:3}] {p}")


def dry_run_report(dups, root: str, dest_dir: str, log_path: str):
    numbered = show_groups(dups, dest_dir, dry_run=True)
    print("\nВсе кандидаты на перемещение:")
    for n, p in numbered:
        try:
            rel = os.path.relpath(p, root)
            if rel.startswith(".."):
                rel = os.path.basename(p)
            target = os.path.join(dest_dir, rel)
            print(f"  [{n:3}] {p}  ->  {target}")
            log(f"DRY-RUN | [{n}] {p} -> {target}", log_path)
        except OSError as e:
            print(f"  [{n:3}] {p}  ->  ошибка: {e}", file=sys.stderr)
            log(f"DRY-RUN ERROR | [{n}] {p}: {e}", log_path)


def auto_move(dups, root: str, dest_dir: str, log_path: str, dry_run: bool):
    """Автоматическое перемещение кандидатов из --auto-from."""
    total = sum(len(p) for p in dups.values())
    total_wasted = 0
    for h, paths in dups.items():
        total_wasted += os.path.getsize(paths[0]) * len(paths)

    print(f"Найдено файлов из источника, дублирующих эталон: {total}, "
          f"освободится {human_size(total_wasted)}")

    if dry_run:
        print("\n[DRY-RUN] Будут перемещены:")
        for h, paths in dups.items():
            for p in paths:
                rel = os.path.relpath(p, root)
                target = os.path.join(dest_dir, rel)
                print(f"  {p}  ->  {target}")
                log(f"DRY-RUN | {p} -> {target}", log_path)
        return

    moved = 0
    freed = 0
    for h, paths in dups.items():
        for p in paths:
            try:
                size = os.path.getsize(p)
                new_path = move_file(p, root, dest_dir)
                moved += 1
                freed += size
                print(f"  Перемещён: {p} -> {new_path}")
                log(f"MOVED | {p} -> {new_path}", log_path)
            except OSError as e:
                print(f"  Не удалось переместить {p}: {e}", file=sys.stderr)
                log(f"ERROR | {p}: {e}", log_path)

    print(f"\nПеремещено: {moved}, освобождено {human_size(freed)}")


def main():
    parser = argparse.ArgumentParser(description="Поиск дубликатов файлов по содержимому")
    parser.add_argument("root", help="Папка для сканирования")
    parser.add_argument("--min-size", type=int, default=1,
                        help="Минимальный размер файла в байтах (по умолчанию 1)")
    parser.add_argument("--dest", default=None,
                        help="Куда перемещать дубликаты (по умолчанию <root>/_duplicates)")
    parser.add_argument("--dry-run", action="store_true",
                        help="Только показать, что было бы сделано, без интерактива")
    parser.add_argument("--log", default=None,
                        help="Путь к лог-файлу (по умолчанию dedupe.log рядом со скриптом)")
    parser.add_argument("--exclude", default="",
                        help="Папки/шаблоны для пропуска через запятую "
                             "(например: Android/data,.thumbnails,node_modules)")
    parser.add_argument("--restore", action="store_true",
                        help="Вернуть файлы из _duplicates обратно по записям MOVED из лога")
    parser.add_argument("--auto-from", default=None,
                        help="Папка-источник внутри root: автоматически переместить "
                             "все файлы из неё, дублирующие файлы вне неё")
    args = parser.parse_args()

    if not os.path.isdir(args.root):
        print(f"Ошибка: '{args.root}' не является папкой", file=sys.stderr)
        sys.exit(1)

    root = os.path.abspath(args.root)
    dest_dir = os.path.abspath(args.dest) if args.dest else os.path.join(root, "_duplicates")
    log_path = os.path.abspath(args.log) if args.log else os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "dedupe.log"
    )
    excludes = [e.strip() for e in args.exclude.split(",") if e.strip()]

    if args.restore:
        print(f"Восстановление из: {dest_dir}")
        log(f"RESTORE START | dest={dest_dir} | dry_run={args.dry_run}", log_path)
        restore(dest_dir, root, log_path, dry_run=args.dry_run)
        log("RESTORE END", log_path)
        return

    if args.auto_from:
        source_dir = os.path.abspath(args.auto_from)
        if not os.path.isdir(source_dir):
            print(f"Ошибка: --auto-from '{source_dir}' не папка", file=sys.stderr)
            sys.exit(1)
        if not (source_dir == root or source_dir.startswith(root + os.sep)):
            print("Ошибка: --auto-from должна быть внутри root", file=sys.stderr)
            sys.exit(1)

        print(f"Сканирую: {root}")
        print(f"Источник (убираем дубли): {source_dir}")
        log(f"SCAN START | root={root} | auto_from={source_dir} | "
            f"dry_run={args.dry_run} | min_size={args.min_size} | excludes={excludes}",
            log_path)

        dups = find_duplicates_against(root, source_dir, args.min_size, excludes)

        if not dups:
            print("Дубликатов из источника в эталоне не найдено.")
            log("SCAN END | no duplicates", log_path)
            return

        auto_move(dups, root, dest_dir, log_path, args.dry_run)
        log("SCAN END | auto move done", log_path)
        return

    print(f"Сканирую: {root} ...")
    if excludes:
        print(f"Исключено: {', '.join(excludes)}")
    log(f"SCAN START | root={root} | dry_run={args.dry_run} | "
        f"min_size={args.min_size} | excludes={excludes}", log_path)

    dups = find_duplicates(root, args.min_size, excludes)

    if not dups:
        print("Дубликатов не найдено.")
        log("SCAN END | no duplicates found", log_path)
        return

    total_wasted = 0
    for h, paths in dups.items():
        size = os.path.getsize(paths[0])
        total_wasted += size * (len(paths) - 1)

    print(f"Найдено групп: {len(dups)}, можно освободить {human_size(total_wasted)}")
    log(f"SCAN END | groups={len(dups)} | wasted={human_size(total_wasted)}", log_path)

    if args.dry_run:
        dry_run_report(dups, root, dest_dir, log_path)
    else:
        interactive_move(dups, root, dest_dir, log_path)


if __name__ == "__main__":
    main()