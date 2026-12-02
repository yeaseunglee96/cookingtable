# 배포 구성요소

- PySide6 / Qt 6.8.3: LGPL v3 / GPL v3 및 Qt 구성요소별 라이선스. Qt 공식 소스의 LGPL/GPL 원문과 설치 wheel의 고지를 함께 보관합니다.
- OpenCV headless 5.0.0.93: Apache 2.0 및 wheel에 포함된 영상 디코더의 개별 라이선스.
- NumPy: BSD-3-Clause 및 포함 라이브러리 라이선스.
- PyInstaller: GPL v2 또는 이후 버전, 실행 파일 배포에 대한 예외 포함.
- CPython과 HTTPS·표준 라이브러리 런타임 DLL(OpenSSL, Expat, libffi, bzip2, liblzma)의 원문 고지는 `licenses/python-runtime/`에 보관합니다.

앱은 PySide6/Qt 라이브러리를 동적으로 로드하며 소스와 빌드 스크립트를 저장소에 함께 제공합니다.
배포 파일의 제3자 라이선스 원문은 `licenses/`에 보관합니다. 특정 구성요소의 원문과 조건이 이 설명보다 우선합니다.

Qt 원문: https://github.com/qt/qtbase/tree/6.8/LICENSES
Qt 소스: https://github.com/qt/qtbase/tree/v6.8.3
PySide6 소스: https://code.qt.io/cgit/pyside/pyside-setup.git/tag/?h=v6.8.3
라이브러리 교체 및 수정된 버전과의 재빌드는 공개된 Python 소스와 build.py로 수행할 수 있습니다.
