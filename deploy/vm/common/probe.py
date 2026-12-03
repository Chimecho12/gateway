"""도달 확인(다중 VM 가이드 1-6). 포트 9 에 연결해 보고 거부 응답이라도 오면 닿음, 시간 초과·경로 없음이면 막힘.

어느 컨테이너에서나 돈다: docker compose cp deploy/vm/common/probe.py <서비스>:/tmp/probe.py
                        docker compose exec <서비스> python /tmp/probe.py 10.10.1.10 10.20.1.20 ...
"""
import socket
import sys

for ip in sys.argv[1:]:
    s = socket.socket()
    s.settimeout(2)
    try:
        s.connect((ip, 9))
        r = "닿음"
    except ConnectionRefusedError:
        r = "닿음"
    except OSError:
        r = "막힘"
    finally:
        s.close()
    print(f"{ip:<15} {r}")
