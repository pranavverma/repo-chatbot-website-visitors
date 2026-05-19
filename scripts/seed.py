#!/usr/bin/env python3
"""
Smoke-test the running chatbot server with a short scripted conversation.

Usage: python scripts/seed.py [server_url]
"""

import asyncio
import json
import sys
import urllib.request

SERVER = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000"


def post(path: str, body: dict) -> dict:
    data = json.dumps(body).encode()
    req = urllib.request.Request(
        f"{SERVER}{path}",
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read())


def get(path: str) -> dict:
    with urllib.request.urlopen(f"{SERVER}{path}") as r:
        return json.loads(r.read())


def main():
    print(f"Target: {SERVER}\n")

    health = get("/health")
    print(f"Health: {health}")

    session = post("/chat/session", {
        "visitor_id": "test_visitor_001",
        "page_url": "http://localhost/demo",
        "metadata": {"source": "seed_script"},
    })
    sid = session["session_id"]
    print(f"\nSession: {sid}")

    questions = [
        "Hi! What can you help me with?",
        "Tell me more about your services.",
    ]
    for q in questions:
        print(f"\n  User: {q}")
        reply = post(f"/chat/message/{sid}", {"message": q})
        print(f"  Bot : {reply['reply']}")

    summary = get("/analytics/summary")
    print(f"\nAnalytics: {summary}")


if __name__ == "__main__":
    main()
