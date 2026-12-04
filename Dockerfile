# 공통 서비스 이미지와 단말·릴레이 실습용 빌드 목표.
# 기반 이미지는 다이제스트로 고정한다(NFR-MAI-07, R2-M7). 바꿀 때는 Dockerfile.node 의 BASE, deploy/vm/sim/Dockerfile.nettools,
# docs/versions.md 를 함께 바꾼다. 상태·비밀·가상환경·node_modules·내려받은 가중치는 .dockerignore 로 빌드 문맥에서 뺀다.
# 비root(uid 10001)로 실행한다. compose 가 쓰기 폴더(/data/*, /policy, /obs)만 바인드로 붙이고 나머지는 read_only 다.
FROM python:3.12-slim@sha256:191083cdf6c7bda8c76158983163ead5d5cf7b77cf3033e805bb0f5296f51b4b AS services
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend ./backend
COPY config ./config
COPY lab/__init__.py lab/config.py lab/store.py ./lab/
COPY lab/models/*.weights.json ./lab/models/
COPY lab/services ./lab/services
COPY lab/tools/__init__.py lab/tools/healthcheck.py lab/tools/ctl.py lab/tools/tcp_gate.py ./lab/tools/
# 루트가 읽기 전용이고 PYTHONDONTWRITEBYTECODE=1 이라 실행 중에는 .pyc 를 쓰지 못한다. 빌드 때 미리 컴파일해 둔다
RUN python -m compileall -q backend config lab \
 && useradd --system --uid 10001 --user-group --no-create-home --shell /usr/sbin/nologin n2sf
USER 10001:10001

FROM services AS terminal
COPY lab/terminal ./lab/terminal
COPY lab/tools/kc_token.py ./lab/tools/
COPY testkit/clients/manifest_client.py ./testkit/clients/

FROM services AS relay-test
COPY lab/tools/bypass.py ./lab/tools/

FROM services AS runtime
