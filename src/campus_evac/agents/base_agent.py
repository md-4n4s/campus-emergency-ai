"""Shared parts of every agent."""


class BaseAgent:
    def __init__(self, agent_id: str) -> None:
        self.agent_id = agent_id
