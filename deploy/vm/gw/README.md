# deploy/vm/gw — 경계 VM

| 항목 | 값 |
|---|---|
| VM | n2sf-gw, CPU 1개(고친 곳 2), 메모리 4096MB |
| 어댑터 | 1 NAT(SSH 127.0.0.1:2231), 2 n2sf-pub(enp0s8), 3 n2sf-ext(enp0s9), 4 host-only n2sf-mgmt(enp0s10) |
| 컨테이너 | gateway_core 10.10.1.10 / zone_b, gateway_egress 10.20.1.10 / zone_b, keycloak 10.10.1.11 / zone_b(--profile iam), control 192.168.60.10 / zone_b, dlp·node_int·pathmon zone_b 만 |
| 파일 | `compose.override.yml`, `.env.example`, `90-n2sf.conf`(sysctl), `daemon.json`(Docker ip-forward 끔), 공통 `../common/guard.nft` |

## 올리는 순서

```bash
cd ~/n2sf-lab
cp deploy/vm/gw/.env.example .env
sudo install -m 644 deploy/vm/gw/daemon.json /etc/docker/daemon.json     # 이미 있으면 "ip-forward": false 만 더한다
sudo install -m 644 deploy/vm/gw/90-n2sf.conf /etc/sysctl.d/90-n2sf.conf
sudo sysctl --system >/dev/null && sudo systemctl restart docker
sudo systemctl enable --now n2sf-guard                                    # gw·term 만
rm -rf state/relay state/node state/terminal state/obs                    # 이 VM 에 남길 영역만
bash deploy/vm/common/clock-sync.sh                                       # 고친 곳 3
docker compose up -d                                                      # Keycloak 도 쓰면: docker compose --profile iam up -d
```

## 확인 명령

```bash
docker compose config --quiet && echo "gw 정상"
docker compose config | grep parent            # enp0s8, enp0s9, enp0s10 세 줄
sysctl net.ipv4.ip_forward                     # = 0
ip -br addr show enp0s8; ip -br addr show enp0s9; ip -br addr show enp0s10   # UP, 주소 없음
sudo nft list table inet n2sf_guard | head -4
docker compose ps --format '{{.Service}} {{.State}}'   # core egress dlp node_int pathmon control (keycloak)
curl -s http://192.168.60.10:8087/healthz      # PC(192.168.60.1)에서. 업무망·외부망에서는 닿지 않아야 한다(E07)
```

`IPv4 forwarding is disabled. Networking will not work.` 경고는 포워딩을 일부러 껐기 때문에 나오는 정상 경고다.
gw 를 끌 때는 "서비스 내리기 → 저장소 닫기 → 끄기", 켤 때는 "저장소 열기 → 서비스 켜기" 순서를 지킨다.

`guard.nft`의 전달·출력 차단은 이름을 명시한 NIC 쌍에 적용된다. 어댑터를 추가하거나 이름을 바꾸면 연결을 열기 전에 규칙의 NIC 범위를 함께 갱신한다.

판정 기록과 내부 확인서는 호스트의 암호화된 볼륨을 열고 `S_STORE`로 지정한 뒤 core를 기동한다. 실습 기본 폴더의 파일은 평문이다.
