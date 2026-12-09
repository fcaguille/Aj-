#!/usr/bin/env python3
"""Arranque seguro: localhost o IP privada Tailscale (100.64.0.0/10)."""
from __future__ import annotations

import argparse
import ipaddress

import uvicorn

from app.config import APP_HOST, APP_PORT


def validate_host(value: str) -> str:
    try:
        address = ipaddress.ip_address(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("Indica una IP literal, por ejemplo 127.0.0.1 o 100.x.y.z") from exc
    tailscale_range = ipaddress.ip_network("100.64.0.0/10")
    localhost = ipaddress.ip_address("127.0.0.1")
    if address != localhost and address not in tailscale_range:
        raise argparse.ArgumentTypeError("Por seguridad solo se permite 127.0.0.1 o una IP del rango Tailscale 100.64.0.0/10")
    return str(address)


def main() -> None:
    parser = argparse.ArgumentParser(description="Media Shelf · biblioteca audiovisual personal")
    parser.add_argument("--host", default=APP_HOST, type=validate_host, help="127.0.0.1 o IP Tailscale 100.x.y.z")
    parser.add_argument("--port", default=APP_PORT, type=int, help="Puerto HTTP (predeterminado: 8000)")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("El puerto debe estar entre 1 y 65535")
    print(f"\n  Media Shelf está lista: http://{args.host}:{args.port}")
    print("  Para Tailscale, usa una IP asignada a este Mac y limita el acceso con tus ACL.\n")
    uvicorn.run("app.main:app", host=args.host, port=args.port, reload=False, access_log=True)


if __name__ == "__main__":
    main()
