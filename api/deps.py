"""Shared singletons: the loaded scorer and the user table."""
from fastapi import Request

from warrant.scorer import Scorer


def get_scorer(request: Request) -> Scorer:
    return request.app.state.scorer


def get_users(request: Request) -> dict:
    return request.app.state.users
