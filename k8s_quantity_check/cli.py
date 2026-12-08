"""Command-line interface."""
import argparse
import json
from pathlib import Path
import sys
from typing import List, Optional
from . import report_bytes, render_text, render_json


class Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise ValueError(message)


def main(argv: Optional[List[str]] = None) -> int:
    parser = Parser(prog='k8s-quantity-check', description='Check saved Kubernetes quantity strings.')
    parser.add_argument('--json', action='store_true', help='write JSON output')
    parser.add_argument('path', nargs='?', help='saved input file')
    try:
        args, unknown = parser.parse_known_args(argv)
        if unknown:
            parser.error('unrecognized arguments: ' + ' '.join(unknown))
        if args.path is None:
            parser.error('the following arguments are required: path')
    except ValueError as exc:
        sys.stderr.write('k8s-quantity-check: ' + json.dumps(str(exc))[1:-1] + '\n')
        return 2
    try:
        report = report_bytes(Path(args.path).read_bytes())
    except (OSError, RecursionError, ValueError, UnicodeError):
        sys.stderr.write('k8s-quantity-check: unreadable input\n')
        return 2
    sys.stdout.write(render_json(report) + '\n' if args.json else render_text(report))
    return int(report['finding_count'] > 0)


if __name__ == '__main__':
    sys.exit(main())
