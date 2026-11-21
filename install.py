#!/usr/bin/env python3
"""Install a live checkout and its optional skills without downloading packages."""

import argparse
import os
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parent


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bin-dir", type=Path, default=Path.home() / ".local/bin")
    parser.add_argument("--codex-home", type=Path,
                        default=Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")))
    parser.add_argument("--claude-home", type=Path,
                        default=Path(os.environ.get("CLAUDE_CONFIG_DIR", Path.home() / ".claude")))
    parser.add_argument("--skip-skills", action="store_true", help="install only the CLI")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    if sys.version_info < (3, 11):
        parser.error("Python 3.11 or newer is required")
    links = [(args.bin_dir / "designmap", ROOT / "bin/designmap")]
    if not args.skip_skills:
        links += [(home / "skills/design-sync", ROOT / "skill")
                  for home in (args.codex_home, args.claude_home)]
    links = [(dest.expanduser().absolute(), source) for dest, source in links]
    # Check every destination first; never overwrite another installation.
    for dest, source in links:
        if (dest.exists() or dest.is_symlink()) and not (
                dest.is_symlink() and dest.resolve() == source):
            parser.error(f"destination already exists: {dest}")
    if not args.dry_run:
        launcher = ROOT / "bin/designmap"
        launcher.chmod(launcher.stat().st_mode | 0o111)
    for dest, source in links:
        if not args.dry_run:
            dest.parent.mkdir(parents=True, exist_ok=True)
            if not dest.is_symlink():
                dest.symlink_to(source, target_is_directory=source.is_dir())
        print(f"{'Would link' if args.dry_run else 'Linked'} {dest} -> {source}")
    if str(args.bin_dir.expanduser().absolute()) not in os.environ.get("PATH", "").split(os.pathsep):
        print(f"Add {args.bin_dir.expanduser().absolute()} to PATH to run designmap.")
    print("Keep this checkout in place; links use the maintained source directly.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
