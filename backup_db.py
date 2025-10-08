#!/usr/bin/env python3
"""
backup_db.py

Creates a timestamped backup of `weekmenu.db` in the `backups/` directory.

Usage:
  python backup_db.py --db weekmenu.db --dest backups --compress --keep 7

Options:
  --db       Path to the sqlite db (default: weekmenu.db)
  --dest     Destination folder for backups (default: backups)
  --compress If set, writes a .gz compressed backup
  --keep     Number of backups to keep (deletes older ones)

"""
import argparse
import os
import shutil
from datetime import datetime
import gzip


def copy_file(src, dst, compress=False):
    if not compress:
        shutil.copy2(src, dst)
        return dst
    # write gz
    with open(src, 'rb') as f_in, gzip.open(dst, 'wb') as f_out:
        shutil.copyfileobj(f_in, f_out)
    return dst


def rotate_backups(dest_dir, keep):
    files = sorted([os.path.join(dest_dir, f) for f in os.listdir(dest_dir)], key=os.path.getmtime, reverse=True)
    for f in files[keep:]:
        try:
            os.remove(f)
            print(f"Removed old backup: {f}")
        except Exception:
            pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--db', default='weekmenu.db')
    ap.add_argument('--dest', default='backups')
    ap.add_argument('--compress', action='store_true')
    ap.add_argument('--keep', type=int, default=0, help='How many backups to keep (0 = keep all)')
    args = ap.parse_args()

    db_path = os.path.abspath(args.db)
    dest_dir = os.path.abspath(args.dest)
    os.makedirs(dest_dir, exist_ok=True)

    if not os.path.exists(db_path):
        print(f"DB not found: {db_path}")
        return

    ts = datetime.now().strftime('%Y%m%d-%H%M%S')
    basename = os.path.basename(db_path)
    out_name = f"{os.path.splitext(basename)[0]}-{ts}.db"
    if args.compress:
        out_name += '.gz'

    out_path = os.path.join(dest_dir, out_name)
    print(f"Backing up {db_path} -> {out_path}")
    copy_file(db_path, out_path, compress=args.compress)
    print("Backup complete")

    if args.keep and args.keep > 0:
        rotate_backups(dest_dir, args.keep)


if __name__ == '__main__':
    main()
