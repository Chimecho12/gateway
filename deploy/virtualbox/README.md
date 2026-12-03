# deploy/virtualbox — VM·망 만들기(호스트 PC, PowerShell)

다중 VM 결과보고서(2026-12-02)의 주소와 고친 여섯 곳을 반영한 VirtualBox 명령이다. 원본 VM `n2sf_lab` 에서 단일 VM 22건이 일치한 뒤 스냅샷 `single-vm-verified` 를 찍고 시작한다.

| VM | CPU/메모리 | 어댑터 | SSH(호스트) |
|---|---|---|---|
| n2sf-gw | 1 / 4096MB | NAT, n2sf-pub, n2sf-ext, host-only(n2sf-mgmt) | 127.0.0.1:2231 |
| n2sf-term1 | 1 / 1024MB | NAT, n2sf-pub | 127.0.0.1:2232 |
| n2sf-term2 | 1 / 1024MB | NAT, n2sf-pub | 127.0.0.1:2233 |
| n2sf-relay | 1 / 1024MB | NAT, n2sf-ext, n2sf-cloud | 127.0.0.1:2234 |
| n2sf-node | 1 / 1024MB | NAT, n2sf-cloud | 127.0.0.1:2235 |

내부 네트워크 어댑터는 모두 무차별 모드 "모두 허용"(macvlan 이 NIC 하나에 MAC 여러 개를 쓴다). 관리망은 PC 192.168.60.1, control 192.168.60.10, 게이트웨이 표기 192.168.60.254(아무에게도 주지 않음).

## 순서

```powershell
# 0) 원본 VM 안에서(복제 전, 인터넷 되는 상태): 차단 규칙·무차별 모드 서비스·netplan 설치
#    bash deploy/vm/common/install-host.sh
# 1) 원본을 끄고 PC 에서
powershell -ExecutionPolicy Bypass -File deploy\virtualbox\create-vms.ps1
powershell -ExecutionPolicy Bypass -File deploy\virtualbox\check-vms.ps1
# 2) 다섯 대 켜기
foreach ($n in "n2sf-gw","n2sf-term1","n2sf-term2","n2sf-relay","n2sf-node") { & "C:\Program Files\Oracle\VirtualBox\VBoxManage.exe" startvm $n --type=headless }
# 3) 각 VM 에서 deploy/vm/<gw|term|relay|node>/README.md 순서
```

## 고친 여섯 곳(다중 VM 결과보고서 8장)과 반영 위치

| # | 가이드 | 실제로 필요했던 것 | 반영 |
|---|---|---|---|
| 1 | VirtualBox 무차별 모드만 설정 | VM 안쪽 NIC 도 무차별 모드. 재부팅해도 유지되게 서비스로 등록(복제 전에 넣으면 5대가 물려받음) | `deploy/vm/common/n2sf-promisc.service`, `install-host.sh` |
| 2 | gw CPU 2개 | Hyper-V 위 NEM 방식이면 gw CPU 1개. 점검에 VBox.log `fall back to NEM` 확인 | `create-vms.ps1`(cpus=1), `check-vms.ps1` |
| 3 | 시계 언급 없음 | 다섯 대 시각 비교·동기화(gw·term 은 차단 규칙을 잠깐 끄고). 자리 비울 때는 상태 저장 대신 끄기 | `deploy/vm/common/clock-sync.sh`, VM 별 README |
| 4 | `--natpf1=delete=ssh` | `--nat-pf1 delete ssh`(띄어 쓰기). 7.2.20 에서 `Missing or invalid argument` | `create-vms.ps1` |
| 5 | 포트 전달 호스트 IP 비움 | `ssh,tcp,127.0.0.1,<포트>,,22`. 비우면 같은 망의 다른 기기에서 SSH 접속 가능 | `create-vms.ps1` |
| 6 | `Select-String '→ 일치'` | `Select-String '→\s+일치'`(화살표 뒤 공백 두 칸) | `count-matches.ps1` |

그 밖에: gw 에서 컨테이너를 켤 때 나오는 `IPv4 forwarding is disabled` 경고는 정상이다. 여러 줄을 붙여 넣을 때는 먼저 `sudo -v` 를 하고 대화형 명령 뒤에 다음 줄을 붙이지 않는다.
