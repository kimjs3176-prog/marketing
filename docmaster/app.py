"""문서의달인 실행 진입점: 인자가 없으면 화면, analyze/template/draft 가 오면 명령줄."""
import sys


def _safe_console() -> None:
    """콘솔 코드페이지가 한글을 못 담아도(예: cp1252) 출력 때문에 죽지 않게 한다."""
    for stream in (sys.stdout, sys.stderr):
        if stream is None:
            continue
        try:
            if stream.isatty():
                stream.reconfigure(errors="replace")
            else:
                stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] in ("analyze", "template", "draft", "pack", "-h", "--help"):
        _safe_console()
        from docmaster.cli import main
        sys.exit(main())
    from docmaster.gui import run
    sys.exit(run())
