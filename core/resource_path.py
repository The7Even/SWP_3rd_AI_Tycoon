import os
import sys


def resource_path(relative_path: str) -> str:
    """개발 환경과 PyInstaller(--onefile/--onedir) 번들 환경 모두에서 data 리소스 경로 반환"""
    base_path = getattr(sys, "_MEIPASS", os.path.abspath("."))
    return os.path.join(base_path, relative_path)


def get_app_dir() -> str:
    """세이브 폴더(saves/)가 생성될 실행 파일 기준 디렉터리 반환"""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.abspath(".")