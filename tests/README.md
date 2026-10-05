# 사진 분류 회귀 검증

저장소 루트에서 개발용 의존성을 설치하고 실행합니다.

```bash
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
```

외부 네트워크나 실제 모델 없이 업로드 형식·손상·용량 검사, 결과 표시,
다운로드·추론 중 다른 경로의 응답, 동시 모델 초기화 및 파일 공개를 확인합니다.
실제 모델을 사용한 확인은 `/photo`에서 JPEG/PNG를 업로드해 별도로 수행합니다.
