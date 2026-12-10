#!/usr/bin/env python3
"""Loopback TCP forwarder for the Istio ingress gateway (stdlib only).

Listens on 127.0.0.1 and ::1 (port 80 by default) and copies bytes to the gateway's ClusterIP. The gateway is a k3s
ServiceLB LoadBalancer, but ServiceLB only adds iptables rules, and WSL2 forwards Windows localhost only to sockets
that are listening in WSL. This listener is that socket, so http://<name>.localhost works from a Windows browser.

It binds the loopback only, so nothing is exposed to the LAN. Run it from the gateway-forward systemd unit
(scripts/systemd/gateway-forward.service), which grants CAP_NET_BIND_SERVICE and nothing else.

Environment: GATEWAY_FORWARD_LISTEN_PORT (default 80), GATEWAY_FORWARD_TARGET (default
istio-ingressgateway ClusterIP 10.43.178.34:80; it is stable unless the Service is recreated).
"""
import asyncio
import os
import socket
import sys

LISTEN_PORT = int(os.environ.get("GATEWAY_FORWARD_LISTEN_PORT", "80"))
TARGET_HOST, _, TARGET_PORT = os.environ.get("GATEWAY_FORWARD_TARGET", "10.43.178.34:80").rpartition(":")
CONNECT_TIMEOUT = 5


async def pipe(reader, writer):
    try:
        while data := await reader.read(65536):
            writer.write(data)
            await writer.drain()
    except (ConnectionError, OSError):
        pass
    finally:
        try:
            writer.close()
        except OSError:
            pass


async def handle(client_reader, client_writer):
    try:
        up_reader, up_writer = await asyncio.wait_for(
            asyncio.open_connection(TARGET_HOST, int(TARGET_PORT)), CONNECT_TIMEOUT)
    except (OSError, asyncio.TimeoutError) as exc:
        print(f"gateway-forward: upstream {TARGET_HOST}:{TARGET_PORT} unreachable: {exc}", file=sys.stderr, flush=True)
        client_writer.close()
        return
    await asyncio.gather(pipe(client_reader, up_writer), pipe(up_reader, client_writer))


async def main():
    servers = []
    for host, family in (("127.0.0.1", socket.AF_INET), ("::1", socket.AF_INET6)):
        try:
            servers.append(await asyncio.start_server(handle, host, LISTEN_PORT, family=family, reuse_address=True))
        except OSError as exc:
            print(f"gateway-forward: cannot listen on [{host}]:{LISTEN_PORT}: {exc}", file=sys.stderr, flush=True)
    if not servers:
        sys.exit(1)
    print(f"gateway-forward: loopback :{LISTEN_PORT} -> {TARGET_HOST}:{TARGET_PORT}", flush=True)
    await asyncio.gather(*(s.serve_forever() for s in servers))


if __name__ == "__main__":
    asyncio.run(main())
