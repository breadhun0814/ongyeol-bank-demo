"""Explicit local maintenance; no network or model execution."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.runtime import RuntimeBusy
from backend.runtime_backup import BackupError, create_backup, restore_backup, verify_backup


def main():
    parser = argparse.ArgumentParser(description="서버를 종료한 뒤 원장과 AI 캐시를 별도 로컬 ZIP으로 옮깁니다. 암호화하지 않습니다.")
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create", help="종료된 원장·AI 캐시 백업")
    create.add_argument("--database", required=True)
    create.add_argument("--output", required=True, help="새 파일 이름, 권장 확장자 .ongyeol-runtime.zip")
    create.add_argument("--confirm-stopped", required=True, action="store_true", help="이전 버전을 포함한 모든 해당 서버를 종료했음을 확인")
    verify = commands.add_parser("verify", help="파일 목록·경로·크기·해시 검사")
    verify.add_argument("--input", required=True)
    restore = commands.add_parser("restore", help="기존 파일이 없는 새 원장 경로와 새 AI 캐시에 복원")
    restore.add_argument("--input", required=True)
    restore.add_argument("--database", required=True)
    args = parser.parse_args()
    try:
        if args.command == "create":result = create_backup(args.database, args.output)
        elif args.command == "verify":result = verify_backup(args.input)
        else:result = restore_backup(args.input, args.database)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (BackupError, RuntimeBusy, OSError) as error:
        print(json.dumps({"error": str(error)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
