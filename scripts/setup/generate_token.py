#!/usr/bin/env python3
"""Prints a random token for WHITE_TOKEN, AGENT_TOKEN or a family profile (64 characters)."""
import secrets

print(secrets.token_urlsafe(48))
