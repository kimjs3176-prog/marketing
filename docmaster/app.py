"""문서의달인 실행 진입점: 인자가 없으면 화면, analyze/template/draft 가 오면 명령줄."""
import sys

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] in ("analyze", "template", "draft", "-h", "--help"):
        from docmaster.cli import main
        sys.exit(main())
    from docmaster.gui import run
    sys.exit(run())
